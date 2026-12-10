"""2. A fresh install: exactly the payload arrives, nothing else; manifest matches; links; idempotent; --copy; collisions."""
import json, os, shutil, sys, unittest
from pathlib import Path
from helpers import KIT, LAUNCHER_NAME, assert_healthy, install, needs_symlinks, project_cmd, run, temp_home

sys.path.insert(0, str(KIT / ".aix" / "scripts"))
import payload  # noqa: E402  the one list of what travels


class FreshInstall(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = self.home / "app"
        install(self.home, self.project)

    def test_payload_arrives_exactly(self):
        for rel, mode in payload.items(KIT):
            if mode == payload.LAYER:
                files = [p for p in (self.project / rel).rglob("*") if p.is_file()]
                lessons = self.project / ".aix/custom/skills/core/lessons-learnt-notes/SKILL.md"
                self.assertEqual(files, [lessons] if rel == ".aix/custom" else [], f"{rel}: the kit has no {rel}; only the lessons are created")
            else:
                self.assertTrue((self.project / rel).exists(), f"{rel} ({mode}) missing")
        for rel in ("tests", "examples", "AIX-DEVELOPMENT.md", "CHANGELOG.md", ".aix/org"):
            self.assertFalse((self.project / rel).exists(), f"{rel} must never travel")

    def test_manifest_hashes_owned_files_only(self):
        recorded = set(json.loads((self.project / ".aix" / "manifest.json").read_text(encoding="utf-8"))["files"])
        owned = {p.as_posix() for p in payload.files(self.project, payload.OWNED)}
        self.assertEqual(recorded, owned)
        self.assertFalse(any(k.startswith((".aix/org", ".aix/custom", ".aix/index", ".aix/manifest")) for k in recorded))

    def test_runtime_links_and_pointers(self):
        for rel in (".claude/skills/core-sdd-workflow", ".github/skills/core-sdd-workflow", ".cursor/skills/core-sdd-workflow",
                    ".agents/skills/core-sdd-workflow", ".opencode/skills/core-sdd-workflow",
                    ".github/copilot-instructions.md", ".cursor/rules/aix.mdc", "GEMINI.md", "CLAUDE.md", ".aix/index.json"):
            self.assertTrue((self.project / rel).exists(), rel)
        agents = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        for section in ("## Rules", "## Navigation", "## Session", "## Output"):
            self.assertIn(section, agents)

    def test_healthy_and_idempotent(self):
        assert_healthy(self, self.project, self.home)
        project_cmd(self.project, self.home, "install")
        assert_healthy(self, self.project, self.home)

    def test_code_find_suggestions_printed_without_terminal(self):
        r = install(self.home, self.home / "app2")
        self.assertIn("Code folders in", r.stdout)
        self.assertIn("no terminal to ask", r.stdout)


class InstallOptions(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)

    def test_copy_mode_makes_real_folders(self):
        project = self.home / "copyapp"
        install(self.home, project, "--copy")
        link = project / ".claude" / "skills" / "core-sdd-workflow"
        self.assertTrue(link.is_dir() and not link.is_symlink())
        assert_healthy(self, project, self.home)

    def test_second_install_with_skip_all(self):
        project = self.home / "twice"
        install(self.home, project)
        marker = project / "docs" / "MINE.md"
        marker.write_text("mine\n", encoding="utf-8")
        r = install(self.home, project, "--skip-all")
        self.assertIn("skipped", r.stdout)
        self.assertTrue(marker.exists())
        assert_healthy(self, project, self.home)

    def test_into_rejects_missing_value(self):
        r = run(["install", "--into"], cwd=KIT, home=self.home, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("needs a directory", r.stdout + r.stderr)
        r = run(["install", "--into", "--copy"], cwd=KIT, home=self.home, check=False)
        self.assertNotEqual(r.returncode, 0)



class Unattended(unittest.TestCase):
    """A script sets up a new clone with one line; `--into` never runs a project's copy onto itself."""
    def setUp(self):
        self.home = temp_home(self); self.project = self.home / "repo"
        (self.project / "ui" / "src").mkdir(parents=True); (self.project / "ui" / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")

    def test_one_line_twice_from_inside_the_project(self):
        line = ["install", "--into", ".", "--agents", "copilot", "--replace-all", "-y"]
        self.project.mkdir(exist_ok=True)
        run(line, cwd=self.project, home=self.home)
        r = run(line, cwd=self.project, home=self.home)   # the kit's aix, from inside: replace all no longer loses what it copies
        self.assertIn("replaced: .aix/config.yaml", r.stdout)
        config = (self.project / ".aix" / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("agents: [copilot]", config)
        self.assertRegex(config, r"code_roots:.*ui", "--yes keeps the suggested code folder")
        self.assertIn("ui", run(["code", "find", "--list"], cwd=self.project, home=self.home).stdout)

    def test_replace_all_keeps_the_projects_choices(self):
        run(["install", "--into", ".", "--agents", "copilot", "-y"], cwd=self.project, home=self.home)
        run(["install", "--into", ".", "--replace-all"], cwd=self.project, home=self.home)   # no --agents this time
        config = (self.project / ".aix" / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("agents: [copilot]", config, "replacing config.yaml keeps the project's own lines")
        self.assertRegex(config, r"code_roots: \[ui\]")
        for other in (".cursor", ".claude", "GEMINI.md", "CLAUDE.md", ".opencode"):
            self.assertFalse((self.project / other).exists(), f"{other}: only Copilot is equipped")

    def test_the_projects_own_copy_refuses_and_unknown_options_stop(self):
        install(self.home, self.project)
        own = self.project / ".aix" / "bin" / LAUNCHER_NAME
        r = run(["install", "--into", ".", "--replace-all"], cwd=self.project, home=self.home, launcher=own, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot install itself onto itself", r.stderr)
        self.assertTrue((self.project / ".aix" / "config.yaml").exists())
        r = run(["install", "--into", ".", "-R"], cwd=self.project, home=self.home, check=False)
        self.assertIn("unknown option -R", r.stderr)


class CopiedSkillFolders(unittest.TestCase):
    """Where no link can be made a skill folder is a copy; a later install brings it up to date in place (on Windows,
    deleting a folder and creating it again at once fails while another program holds one of its files)."""
    def setUp(self):
        import sys, tempfile
        sys.path.insert(0, str(KIT / ".aix" / "scripts"))
        import linkfs
        self.linkfs = linkfs
        self.root = Path(tempfile.mkdtemp(prefix="aix-test-")); self.addCleanup(shutil.rmtree, self.root, True)
        self.src = self.root / "src"; (self.src / "sub").mkdir(parents=True)
        (self.src / "SKILL.md").write_text("one", encoding="utf-8"); (self.src / "sub" / "b.md").write_text("two", encoding="utf-8")

    def test_only_what_differs_is_written_and_the_folder_is_kept(self):
        dst = self.root / "dst"
        self.assertEqual(self.linkfs.link_or_copy(self.src, dst, copy=True), "copied")
        folder, kept = dst.stat().st_ino, (dst / "sub" / "b.md").stat().st_mtime_ns
        (dst / "extra.md").write_text("x", encoding="utf-8"); (dst / "SKILL.md").write_text("old", encoding="utf-8")
        (self.src / "new").mkdir(); (self.src / "new" / "c.md").write_text("three", encoding="utf-8")
        self.assertEqual(self.linkfs.link_or_copy(self.src, dst, copy=True), "copied")
        self.assertEqual(sorted(p.relative_to(dst).as_posix() for p in dst.rglob("*")), ["SKILL.md", "new", "new/c.md", "sub", "sub/b.md"])
        self.assertEqual((dst / "SKILL.md").read_text(encoding="utf-8"), "one")
        self.assertEqual(dst.stat().st_ino, folder, "the folder itself is never deleted")
        self.assertEqual((dst / "sub" / "b.md").stat().st_mtime_ns, kept, "an unchanged file is not written again")

    @needs_symlinks
    def test_a_link_that_leads_nowhere_never_touches_the_folder(self):
        """A system that makes links that do not resolve (seen on Windows): every try is made under a side name and
        removed there; the skill folder is a plain copy, made once, with nothing of the tries left next to it."""
        from unittest import mock
        real = os.symlink
        tries = []
        def broken(target, at, target_is_directory=False):
            tries.append(Path(at).name); real(str(self.root / "nowhere"), at, target_is_directory=target_is_directory)
        dst = self.root / "agent" / "skills" / "one"
        with mock.patch.object(self.linkfs.os, "symlink", broken):
            self.assertEqual(self.linkfs.link_or_copy(self.src, dst, copy=False), "copied (symlink unavailable)")
        self.assertEqual(tries, ["one.aix-link0", "one.aix-link1"], "relative, then absolute; never at the folder itself")
        self.assertTrue(dst.is_dir() and not dst.is_symlink())
        self.assertEqual(sorted(p.name for p in dst.parent.iterdir()), ["one"])
        self.assertEqual((dst / "SKILL.md").read_text(encoding="utf-8"), "one")

    def test_a_refused_link_goes_straight_to_a_copy(self):
        """A user not allowed to make links (Windows without developer mode): one try, refused, then a plain copy."""
        from unittest import mock
        tries = []
        def refused(target, at, target_is_directory=False):
            tries.append(Path(at).name); raise OSError(1314, "A required privilege is not held by the client")
        dst = self.root / "agent" / "skills" / "one"
        with mock.patch.object(self.linkfs.os, "symlink", refused):
            self.assertEqual(self.linkfs.link_or_copy(self.src, dst, copy=False), "copied (symlink unavailable)")
        self.assertEqual(tries, ["one.aix-link0"])
        self.assertEqual(sorted(p.name for p in dst.parent.iterdir()), ["one"])
        self.assertEqual((dst / "SKILL.md").read_text(encoding="utf-8"), "one")

    @needs_symlinks
    def test_a_working_link_lands_at_the_folder(self):
        dst = self.root / "agent" / "skills" / "one"
        self.assertEqual(self.linkfs.link_or_copy(self.src, dst, copy=False), "linked")
        self.assertTrue(dst.is_symlink() and (dst / "SKILL.md").exists())
        self.assertEqual(sorted(p.name for p in dst.parent.iterdir()), ["one"])

if __name__ == "__main__":
    unittest.main()
