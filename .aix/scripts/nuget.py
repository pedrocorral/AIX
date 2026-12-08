"""Leaf: what a .NET project takes from NuGet, read from its files without the SDK.

The whole tree of a project, when a file holds it: `packages.lock.json` beside the project (committed when
`RestorePackagesWithLockFile` is on), else `obj/project.assets.json` (what `dotnet restore` wrote on this machine),
and an old `packages.config` (it lists every package). Without any of them, the direct `PackageReference` lines of
the project (`.csproj`, `.fsproj`, `.vbproj`, `Directory.Build.props`): the version on the line, or the one
`Directory.Packages.props` manages (the nearest above the project), with `$(Property)` read from those files. deps.dev
has no dependency graph for NuGet, so what a direct package pulls in is not known until the project is restored or
locked: `direct_only` names those projects.

A version is `1.2.3` or `[1.2.3]`; a range (`[1.0,2.0)`) or a floating one (`1.*`) names none: listed as unresolved,
and a finding of `aix code security` (VUL-DEP-001). Conditions are not read: every line of the file counts."""
import os, re
import xml.etree.ElementTree as ET
from pathlib import Path

from codefiles import rel
from manifests import _child, _json, _local, _text, manifest_files

ECO = "NuGet"
PROJECTS = ("*.csproj", "*.fsproj", "*.vbproj", "Directory.Build.props", "Directory.Build.targets")
CENTRAL = "Directory.Packages.props"
SHARED = ("Directory.Build.props", CENTRAL)   # where the properties of a project also come from
EXACT = re.compile(r"^\[?\s*(\d[\w.+-]*)\s*\]?$")
PROPERTY = re.compile(r"\$\(([\w.]+)\)")
LICENCE_URL = (("licenses.nuget.org/", None), ("apache.org/licenses/LICENSE-2.0", "Apache-2.0"), ("opensource.org/licenses/MIT", "MIT"),
               ("opensource.org/licenses/BSD-3-Clause", "BSD-3-Clause"), ("go.microsoft.com/fwlink/?LinkId=329770", "MICROSOFT .NET LIBRARY"))


def _xml(f: Path):
    try:
        return ET.fromstring(_text(f).lstrip("﻿"))
    except ET.ParseError:
        return None


def _items(xml, tag: str) -> list:
    """(name, version as written) of every `<tag Include="name" Version="1.2.3" />`; the version may be a child element."""
    out = []
    for node in (n for n in xml.iter() if _local(n.tag) == tag):
        name = (node.get("Include") or node.get("Update") or "").strip()
        if name:
            out.append((name, (node.get("VersionOverride") or node.get("Version") or _child(node, "Version")).strip()))
    return out


def _properties(xml) -> dict:
    return {_local(p.tag): (p.text or "").strip() for group in xml.iter() if _local(group.tag) == "PropertyGroup" for p in group}


def _above(folder: Path, root: Path, name: str):
    """The nearest file of that name in the folder or above it, not above the project."""
    for d in [folder, *folder.parents]:
        if (d / name).is_file():
            return d / name
        if d == root:
            break
    return None


class _Settings:
    """What the files above a project give it: properties and centrally managed versions, read once per file."""
    def __init__(self, root: Path):
        self.root, self.read = root, {}

    def of(self, folder: Path) -> tuple:
        """(properties, {package lower: version}) for a project in that folder."""
        props, versions = {}, {}
        for f in filter(None, (_above(folder, self.root, name) for name in SHARED)):
            if f not in self.read:
                xml = _xml(f)
                self.read[f] = (_properties(xml), dict((n.lower(), v) for n, v in _items(xml, "PackageVersion"))) if xml is not None else ({}, {})
            props.update(self.read[f][0]); versions.update(self.read[f][1])
        return props, versions


def _exact(version: str, props: dict) -> str:
    """The one version the text names, properties filled in; "" for a range, a floating version or nothing."""
    m = EXACT.match(PROPERTY.sub(lambda p: props.get(p.group(1), p.group(0)), version))
    return m.group(1) if m else ""


def _locked(lock: Path) -> list:
    """(name, version) of a packages.lock.json: direct and transitive packages of every target framework."""
    frameworks = _json(lock).get("dependencies") or {}
    return sorted({(name, entry.get("resolved", "")) for packages in frameworks.values() if isinstance(packages, dict)
                   for name, entry in packages.items() if isinstance(entry, dict) and entry.get("type") != "Project" and entry.get("resolved")})


def _restored(assets: Path) -> list:
    """(name, version) of an obj/project.assets.json: every package the restore resolved."""
    libraries = _json(assets).get("libraries") or {}
    return sorted(tuple(key.split("/", 1)) for key, entry in libraries.items() if "/" in key and isinstance(entry, dict) and entry.get("type") == "package")


def _tree(project: Path):
    """(packages, the file to name) when a file beside the project holds its whole tree, else None."""
    lock, assets = project.parent / "packages.lock.json", project.parent / "obj" / "project.assets.json"
    if project.name.startswith("Directory."):
        return None
    if lock.is_file():
        return _locked(lock), rel(lock)
    return (_restored(assets), rel(project)) if assets.is_file() else None


def _declared(project: Path, xml, settings: _Settings) -> tuple:
    """(direct [(name, version)], unresolved [names]) from the PackageReference lines of one project file."""
    props, managed = settings.of(project.parent)
    props = {**props, **_properties(xml)}
    direct, unresolved = [], []
    for name, written in _items(xml, "PackageReference") + _items(xml, "GlobalPackageReference"):
        version = _exact(written or managed.get(name.lower(), ""), props)
        (direct if version else unresolved).append((name, version) if version else name)
    return direct, unresolved


def read(root: Path) -> dict:
    """{locked, direct: [(ecosystem, name, version, file)], unresolved: ["file: name"], direct_only: [project files]}
    for every project below the root; `locked` entries come from a whole tree and need no resolution."""
    out, settings = dict(locked=[], direct=[], unresolved=[], direct_only=[]), _Settings(root)
    for f in manifest_files(root, "packages.config"):
        xml = _xml(f)
        out["locked"] += [(ECO, n.get("id"), n.get("version"), rel(f)) for n in (xml.iter("package") if xml is not None else []) if n.get("id") and n.get("version")]
    for project in sorted(f for pattern in (*PROJECTS, CENTRAL) for f in manifest_files(root, pattern)):
        _read_project(project, settings, out)
    return out


def _read_project(project: Path, settings: _Settings, out: dict):
    tree, xml = _tree(project), _xml(project)
    if tree:
        out["locked"] += [(ECO, name, version, tree[1]) for name, version in tree[0]]
    elif xml is not None:
        direct, unresolved = _declared(project, xml, settings)
        out["direct"] += [(ECO, name, version, rel(project)) for name, version in direct]
        out["unresolved"] += [f"{rel(project)}: {name}" for name in unresolved]
        if direct and not project.name.startswith("Directory."):
            out["direct_only"].append(rel(project))


def floating(root: Path) -> list:
    """(file, line, text) of every package line whose version is a range or floats (`1.*`, `[1.0,2.0)`)."""
    out = []
    for f in sorted(f for pattern in (*PROJECTS, CENTRAL) for f in manifest_files(root, pattern)):
        for i, line in enumerate(_text(f).splitlines(), 1):
            m = re.search(r"<(?:PackageReference|PackageVersion|GlobalPackageReference)\b[^>]*\bVersion(?:Override)?\s*=\s*\"([^\"$]*[*,][^\"]*)\"", line)
            if m:
                out.append((rel(f), i, line.strip()))
    return out


# ---- licences: the global packages folder ----------------------------------------------------------------------------

def _licence(nuspec: str) -> str:
    """The licence a .nuspec names: an SPDX expression, or the id its licence URL stands for; "" for a file or nothing."""
    m = re.search(r"<license\s+type=\"expression\"[^>]*>([^<]+)</license>", nuspec)
    if m:
        return m.group(1).strip()
    url = re.search(r"<licenseUrl>([^<]+)</licenseUrl>", nuspec)
    for marker, licence in LICENCE_URL if url else ():
        if marker in url.group(1):
            return licence or url.group(1).split(marker, 1)[1].strip("/")
    return url.group(1).strip() if url else ""


def installed(root: Path) -> list:
    """(name, version, licence, 'nuget') for the project's packages present in the global packages folder."""
    cache = Path(os.environ.get("NUGET_PACKAGES") or (Path.home() / ".nuget" / "packages"))   # aix: accepted VUL-SECRET-001 the person's own NUGET_PACKAGES names their package cache; nothing crosses a trust boundary
    found = read(root)
    out = []
    for name, version in sorted({(d[1], d[2]) for d in found["locked"] + found["direct"]}):
        nuspec = cache / name.lower() / version.lower() / f"{name.lower()}.nuspec"
        if nuspec.is_file():
            out.append((name, version, _licence(_text(nuspec)), "nuget"))
    return out
