"""NuGet in the dependency tools (nuget.py, read by cvecheck, sbom, licenses and depscan), offline. A project's
whole tree comes from `packages.lock.json`, else from `obj/project.assets.json`, an old `packages.config` lists
everything; without them the direct `PackageReference` lines, the version from the line, from a property or from
`Directory.Packages.props`. A range or a floating version names no version: unresolved, and a finding. Licences
come from the `.nuspec` files of the global packages folder. @tests TS-KIT-001"""
import json, sys, unittest
from pathlib import Path

from helpers import KIT, install, project_cmd, temp_home

sys.path.insert(0, str(KIT / ".aix" / "scripts"))
import cvecheck, nuget, sbom  # noqa: E402

PROJECT = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>{props}</PropertyGroup><ItemGroup>{items}</ItemGroup></Project>\n'
FILES = {
    "Directory.Packages.props": PROJECT.format(props="<SerilogVersion>3.1.1</SerilogVersion>",
                                               items='<PackageVersion Include="Serilog" Version="$(SerilogVersion)" /><PackageVersion Include="Polly" Version="8.2.0" />'),
    "src/Api/Api.csproj": PROJECT.format(props="<DapperVersion>2.1.35</DapperVersion>", items='<PackageReference Include="serilog" /><PackageReference Include="Polly" VersionOverride="8.4.0" />'
                                         '<PackageReference Include="Dapper" Version="$(DapperVersion)" /><PackageReference Include="Floating" Version="1.*" />'
                                         '<PackageReference Include="Ranged"><Version>[1.0,2.0)</Version></PackageReference><PackageReference Include="Bracketed" Version="[4.0.1]" />'),
    "src/Locked/Locked.csproj": PROJECT.format(props="", items='<PackageReference Include="Newtonsoft.Json" Version="12.0.1" />'),
    "src/Locked/packages.lock.json": json.dumps({"version": 1, "dependencies": {"net8.0": {
        "Newtonsoft.Json": {"type": "Direct", "requested": "[12.0.1, )", "resolved": "12.0.1"},
        "System.Memory": {"type": "Transitive", "resolved": "4.5.5"}, "core": {"type": "Project"}}}}),
    "src/Restored/Restored.csproj": PROJECT.format(props="", items='<PackageReference Include="Humanizer" Version="2.14.1" />'),
    "src/Restored/obj/project.assets.json": json.dumps({"libraries": {"Humanizer/2.14.1": {"type": "package"}, "Humanizer.Core/2.14.1": {"type": "package"}, "Core/1.0.0": {"type": "project"}}}),
    "legacy/packages.config": '<?xml version="1.0" encoding="utf-8"?>\n<packages><package id="EntityFramework" version="6.1.3" targetFramework="net461" /></packages>\n',
    "legacy/Legacy.csproj": '<Project ToolsVersion="15.0" xmlns="http://schemas.microsoft.com/developer/msbuild/2003"><ItemGroup><Reference Include="System" /></ItemGroup></Project>\n',
    "broken/Broken.csproj": "<Project><ItemGroup>",
}
NUSPEC = '<?xml version="1.0"?><package><metadata><id>{id}</id>{licence}</metadata></package>\n'
CACHE = {
    "dapper/2.1.35/dapper.nuspec": NUSPEC.format(id="Dapper", licence='<license type="expression">Apache-2.0</license>'),
    "newtonsoft.json/12.0.1/newtonsoft.json.nuspec": NUSPEC.format(id="Newtonsoft.Json", licence="<licenseUrl>https://licenses.nuget.org/MIT</licenseUrl>"),
    "humanizer/2.14.1/humanizer.nuspec": NUSPEC.format(id="Humanizer", licence='<license type="file">LICENSE</license>'),
    "entityframework/6.1.3/entityframework.nuspec": NUSPEC.format(id="EntityFramework", licence="<licenseUrl>http://www.apache.org/licenses/LICENSE-2.0.html</licenseUrl>"),
    "polly/8.4.0/polly.nuspec": NUSPEC.format(id="Polly", licence='<license type="expression">GPL-3.0-only</license>'),
}


def write(root: Path, files: dict):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


class Reader(unittest.TestCase):
    def setUp(self):
        self.root = temp_home(self) / "app"
        write(self.root, FILES)
        self.found = nuget.read(self.root)

    def at(self, key: str, file: str) -> list:
        return sorted((d[1], d[2]) for d in self.found[key] if d[3].endswith(file))

    def test_direct_packages_take_the_version_of_the_line_a_property_or_the_central_file(self):
        self.assertEqual(self.at("direct", "Api.csproj"), [("Bracketed", "4.0.1"), ("Dapper", "2.1.35"), ("Polly", "8.4.0"), ("serilog", "3.1.1")])
        self.assertEqual(sorted(u.rsplit(": ", 1)[1] for u in self.found["unresolved"]), ["Floating", "Ranged"])
        self.assertEqual([Path(p).name for p in self.found["direct_only"]], ["Api.csproj"])

    def test_a_lock_file_a_restore_and_packages_config_hold_the_whole_tree(self):
        self.assertEqual(self.at("locked", "Locked/packages.lock.json"), [("Newtonsoft.Json", "12.0.1"), ("System.Memory", "4.5.5")])
        self.assertEqual(self.at("locked", "Restored.csproj"), [("Humanizer", "2.14.1"), ("Humanizer.Core", "2.14.1")])
        self.assertEqual(self.at("locked", "packages.config"), [("EntityFramework", "6.1.3")])
        self.assertEqual(self.at("direct", "Locked.csproj") + self.at("direct", "Restored.csproj"), [], "a tree replaces the lines of its project")

    def test_floating_versions_and_licences(self):
        self.assertEqual([(Path(f).name, text[:44]) for f, _line, text in nuget.floating(self.root)], [("Api.csproj", '<Project Sdk="Microsoft.NET.Sdk"><PropertyGr')])
        cache = self.root.parent / "packages"; write(cache, CACHE)
        self.addCleanup(nuget.os.environ.pop, "NUGET_PACKAGES", None); nuget.os.environ["NUGET_PACKAGES"] = str(cache)
        self.assertEqual({name: licence for name, _v, licence, _e in nuget.installed(self.root)},
                         {"Dapper": "Apache-2.0", "Newtonsoft.Json": "MIT", "Humanizer": "", "EntityFramework": "Apache-2.0", "Polly": "GPL-3.0-only"})

    def test_the_cve_check_queries_trees_as_they_are_and_direct_packages_alone(self):
        deps, stats = cvecheck.all_dependencies(self.root)
        self.assertEqual(len([d for d in deps if d[0] == "NuGet"]), 9)
        self.assertEqual((stats["direct"], stats["transitive"], len(stats["unresolved"]), len(stats["direct_only"])), (4, 0, 2, 1))
        self.assertEqual(sbom.purl("NuGet", "Newtonsoft.Json", "12.0.1"), "pkg:nuget/Newtonsoft.Json@12.0.1")


class ThroughTheTools(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self); self.project = self.home / "app"
        write(self.project, FILES); write(self.home / "packages", CACHE)
        install(self.home, self.project)

    def test_licences_and_the_floating_version(self):
        out = project_cmd(self.project, self.home, "code", "licenses", extra_env={"NUGET_PACKAGES": str(self.home / "packages")}, check=False).stdout
        self.assertIn("installed packages 5 (nuget 5)", out)
        self.assertRegex(out, r"STRONG   Polly 8\.4\.0  GPL-3\.0-only  \(nuget\)")
        self.assertRegex(out, r"UNKNOWN  Humanizer 2\.14\.1  \(none\)")
        self.assertIn("NOT INSTALLED  System.Memory", out)
        out = project_cmd(self.project, self.home, "code", "security", check=False).stdout
        self.assertRegex(out, r"src/Api/Api\.csproj:1  unbounded dependency range")


if __name__ == "__main__":
    unittest.main()
