"""6. Skills: listing, info, use/default between implementations of one class, disable/enable, unknown names."""
import io, os, stat, tarfile, unittest
from pathlib import Path
from helpers import KIT, assert_healthy, config, install, project_cmd, temp_home

ACME = KIT / "examples" / "acme"


class SkillsInAnOrganisationProject(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = self.home / "app"
        install(self.home, self.project, "--from", ACME)

    def test_list_and_info(self):
        out = project_cmd(self.project, self.home, "skills").stdout
        self.assertIn("SKILL", out)
        self.assertIn("recommended", out)
        self.assertIn("core-sdd-workflow", out)
        info = project_cmd(self.project, self.home, "skills", "info", "implement-endpoint").stdout
        self.assertIn("layer:       org", info)
        self.assertIn("@acme/django-endpoint", info)
        self.assertIn("aix skills use implement-endpoint implement-endpoint", info, "the alternative must show its use line")

    def test_use_and_default(self):
        project_cmd(self.project, self.home, "skills", "use", "implement-endpoint", "implement-endpoint")
        info = project_cmd(self.project, self.home, "skills", "info", "implement-endpoint").stdout
        self.assertIn("layer:       kit", info)
        self.assertIn("chosen by config use", info)
        self.assertRegex(config(self.project), r'(?m)^  implement-endpoint: "implement-endpoint"', "use: map entry")
        target = (self.project / ".claude" / "skills" / "implement-endpoint" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: implement-endpoint", target)
        project_cmd(self.project, self.home, "skills", "use", "implement-endpoint", "default")
        info = project_cmd(self.project, self.home, "skills", "info", "implement-endpoint").stdout
        self.assertIn("layer:       org", info)
        self.assertNotRegex(config(self.project), r"(?m)^use:")
        assert_healthy(self, self.project, self.home)

    def test_use_rejects_unknown_implementation(self):
        r = project_cmd(self.project, self.home, "skills", "use", "implement-endpoint", "nope", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Known:", r.stdout + r.stderr)


class SkillsSwitches(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = self.home / "app"
        install(self.home, self.project)

    def test_disable_unlinks_and_enable_relinks(self):
        link = self.project / ".claude" / "skills" / "core-find-doc"
        self.assertTrue(link.exists())
        project_cmd(self.project, self.home, "skills", "disable", "core-find-doc")
        self.assertFalse(link.exists())
        self.assertRegex(config(self.project), r"(?m)^disabled_skills: \[core-find-doc\]")
        self.assertIn("disabled", project_cmd(self.project, self.home, "skills", "info", "core-find-doc").stdout)
        project_cmd(self.project, self.home, "skills", "enable", "core-find-doc")
        self.assertTrue(link.exists())
        assert_healthy(self, self.project, self.home)

    def test_show_and_unknown(self):
        self.assertIn("---", project_cmd(self.project, self.home, "skills", "show", "core-find-doc").stdout)
        r = project_cmd(self.project, self.home, "skills", "info", "nope", check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_every_command_on_one_skill_names_the_add_for_a_registry_skill(self):
        """A skill of the registry not added yet (reported: `aix skills enable ponytail` said only "unknown skill"):
        every command on one skill but enable says it is not installed and names `aix skills add`; a name nowhere stays
        unknown. `enable` adds it (test_registry downloads; EnableAddsFromTheRegistry checks the hand-over offline)."""
        for command in (["disable"], ["show"], ["use"], ["always"], ["on-demand"]):
            args = [*command, "ponytail", *(["default"] if command == ["use"] else [])]
            r = project_cmd(self.project, self.home, "skills", *args, check=False)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertIn("not installed yet: `aix skills add ponytail`", r.stderr, args)
            r = project_cmd(self.project, self.home, "skills", command[0], "nope", *args[2:], check=False)
            self.assertIn("unknown skill 'nope'", r.stderr, command)

    def test_registry_listing_shows_classes(self):
        out = project_cmd(self.project, self.home, "skills", "registry").stdout
        self.assertIn("caveman", out)
        self.assertIn("class coach/grill-me", out)


class EnableAddsFromTheRegistry(unittest.TestCase):
    """`aix skills enable NAME` on a skill of the registry not added yet runs `add` for it, with the options given;
    an installed name is enabled; an unknown name stops the command before anything is added."""
    def setUp(self):
        import sys
        from unittest import mock
        sys.path.insert(0, str(KIT / ".aix" / "scripts"))
        import skills
        self.skills, self.extern = skills, mock.Mock()
        cat = {"core-find-doc": {"path": KIT}, "caveman": {"path": KIT}}   # caveman: downloaded before, disabled since
        registry = lambda c: {n: {} for n in ("ponytail", "caveman") if n not in c}   # as the real one: not downloaded only
        for name, value in (("catalogue", lambda: cat), ("available_from_registry", registry),
                            ("_extern", lambda _a: self.extern), ("cmd_enable", mock.Mock())):
            patcher = mock.patch.object(skills, name, value)
            patcher.start(); self.addCleanup(patcher.stop)

    def test_a_registry_skill_is_added_with_the_options(self):
        with _quiet():
            self.skills.cmd_enable_all(["ponytail", "core-find-doc", "--on-demand", "--extra", "ponytail-review"])
        self.extern.main.assert_called_once_with(["add", "ponytail", "--on-demand", "--extra", "ponytail-review"])
        self.skills.cmd_enable.assert_called_once_with("core-find-doc")

    def test_a_skill_downloaded_before_is_not_downloaded_again(self):
        with _quiet():
            self.skills.cmd_enable_all(["caveman"])
        self.extern.main.assert_not_called()
        self.skills.cmd_enable.assert_called_once_with("caveman")

    def test_an_unknown_name_stops_before_any_download(self):
        with _quiet(), self.assertRaises(SystemExit):
            self.skills.cmd_enable_all(["ponytail", "nope"])
        self.extern.main.assert_not_called()


@unittest.skipIf(os.name == "nt", "Windows files have no executable bit")
class ADownloadedSkillKeepsItsExecutableFiles(unittest.TestCase):
    """A registry skill arrives as a GitHub archive: a script stored executable there is executable in the project,
    every other file is not."""
    def setUp(self):
        import sys, tempfile
        sys.path.insert(0, str(KIT / ".aix" / "scripts"))
        import extern
        self.extern = extern
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "ponytail"

    @staticmethod
    def _archive(files: dict):
        """An archive as GitHub serves one: top folder, then the repository's files, each with its mode."""
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            for rel, mode in files.items():
                info = tarfile.TarInfo(f"repo-main/{rel}"); info.mode = mode; info.size = 3
                tar.addfile(info, io.BytesIO(b"#!\n"))
        data.seek(0)
        return tarfile.open(fileobj=data, mode="r:gz")

    def test_the_executable_bit_comes_from_the_archive(self):
        tar = self._archive({"skills/ponytail/SKILL.md": 0o644, "skills/ponytail/scripts/run.sh": 0o755,
                             "skills/other/scripts/run.sh": 0o755})
        self.extern.extract_subdir(tar, "repo-main", "skills/ponytail", self.dest)
        self.assertTrue(os.access(self.dest / "scripts" / "run.sh", os.X_OK), "the script lost its executable bit")
        self.assertFalse(os.access(self.dest / "SKILL.md", os.X_OK), "a plain file became executable")

    def test_nothing_else_of_the_mode_is_taken(self):
        tar = self._archive({"skills/ponytail/SKILL.md": 0o600, "skills/ponytail/scripts/run.sh": 0o4777})
        self.extern.extract_subdir(tar, "repo-main", "skills/ponytail", self.dest)
        plain = stat.S_IMODE((self.dest / "SKILL.md").stat().st_mode)
        mode = stat.S_IMODE((self.dest / "scripts" / "run.sh").stat().st_mode)
        self.assertEqual(mode & ~0o111, plain, f"more than the executable bit came from the archive: {oct(mode)}")
        self.assertTrue(mode & stat.S_IXUSR)


class AddSaysLastWhatIsLeftToThePerson(unittest.TestCase):
    """A registry entry with `after_add` (a step that changes the agents' settings is the person's to take): `add`
    says it when the command ends, after everything the installation prints; an entry without it says nothing."""
    def setUp(self):
        import sys
        from unittest import mock
        sys.path.insert(0, str(KIT / ".aix" / "scripts"))
        import extern
        self.extern, self.said = extern, []
        reg = {"withnote": {"kind": "method", "group": "specific", "after_add": "turn its check on yourself."},
               "plain": {"kind": "method", "group": "specific"}}
        for name, value in (("registry", lambda: reg), ("install_one", mock.Mock()), ("_say_last", self.said.append)):
            patcher = mock.patch.object(extern, name, value)
            patcher.start(); self.addCleanup(patcher.stop)

    def test_the_note_of_the_entry_is_said(self):
        self.extern.cmd_add(["plain", "withnote"], always=False, on_demand=False, extra=[])
        self.assertEqual(self.said, ["\nwithnote: turn its check on yourself."])

    def test_every_note_in_the_registry_is_text(self):
        import json
        reg = json.loads((KIT / ".aix" / "skills" / "extern" / "registry.json").read_text(encoding="utf-8"))
        notes = {n: e["after_add"] for n, e in reg.items() if not n.startswith("_") and "after_add" in e}
        self.assertIn("impeccable", notes)
        for name, note in notes.items():
            self.assertTrue(isinstance(note, str) and note.strip(), name)


def _quiet():
    import contextlib, io
    return contextlib.redirect_stdout(io.StringIO())


if __name__ == "__main__":
    unittest.main()
