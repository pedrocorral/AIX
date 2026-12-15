"""9. Third-party skills from the registry (network): add a classed skill, it becomes the class implementation; update; remove.
Runs only with AIX_TEST_NETWORK=1 (downloads a tarball from GitHub)."""
import os
import unittest
from helpers import assert_healthy, config, has_network, install, project_cmd, temp_home


@unittest.skipUnless(has_network(), "set AIX_TEST_NETWORK=1 to run the download tests")
class RegistryDownloads(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = self.home / "app"
        install(self.home, self.project)

    def test_classed_entry_becomes_the_implementation(self):
        r = project_cmd(self.project, self.home, "skills", "add", "grill-me")
        self.assertIn("now the implementation of coach-grill-me", r.stdout)
        skill = self.project / ".aix" / "skills" / "extern" / "grill-me" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        self.assertIn("name: coach-grill-me", text)
        self.assertIn("class: coach/grill-me", text)
        self.assertIn('id: "@mattpocock/grill-me"', text)
        self.assertRegex(config(self.project), r'(?m)^  coach-grill-me: "@mattpocock/grill-me"')
        info = project_cmd(self.project, self.home, "skills", "info", "coach-grill-me").stdout
        self.assertIn("@mattpocock/grill-me", info)
        self.assertIn("also:        coach-grill-me (kit layer)", info)
        project_cmd(self.project, self.home, "skills", "use", "coach-grill-me", "default")
        self.assertIn("id:          coach-grill-me", project_cmd(self.project, self.home, "skills", "info", "coach-grill-me").stdout)
        project_cmd(self.project, self.home, "skills", "update", "grill-me")
        project_cmd(self.project, self.home, "skills", "remove", "grill-me")
        self.assertFalse(skill.exists())
        self.assertNotRegex(config(self.project), r"(?m)^use:")
        assert_healthy(self, self.project, self.home)

    def test_enable_adds_a_skill_not_installed_yet(self):
        project_cmd(self.project, self.home, "skills", "enable", "caveman", "--on-demand")
        self.assertTrue((self.project / ".claude" / "skills" / "caveman").exists())
        project_cmd(self.project, self.home, "skills", "remove", "caveman")

    def test_bare_entry_keeps_its_name(self):
        project_cmd(self.project, self.home, "skills", "add", "caveman", "--on-demand")
        self.assertTrue((self.project / ".claude" / "skills" / "caveman").exists())
        project_cmd(self.project, self.home, "skills", "remove", "caveman")
        assert_healthy(self, self.project, self.home)

    def test_a_skill_with_a_launcher_can_run_it(self):
        """impeccable: a large skill with a launcher its repository stores executable. It passes the scan without --force,
        is on demand (a specific skill), and the launcher is executable in the project and through a runtime's link.
        `add` ends with what it left to the person: the automatic check, which changes the agents' settings."""
        added = project_cmd(self.project, self.home, "skills", "add", "impeccable").stdout
        self.assertIn("impeccable: its automatic check after each edit is off", added)
        self.assertRegex(added, r"found setup issues\": it means this\.\s*\Z", "what is left to the person is the last thing printed")
        self.assertIn("state:       on-demand", project_cmd(self.project, self.home, "skills", "info", "impeccable").stdout)
        if os.name != "nt":   # Windows files have no executable bit
            for folder in (".aix/skills/extern", ".claude/skills"):
                self.assertTrue(os.access(self.project / folder / "impeccable" / "scripts" / "impeccable", os.X_OK), folder)
        assert_healthy(self, self.project, self.home)
        project_cmd(self.project, self.home, "skills", "remove", "impeccable")
        self.assertFalse((self.project / ".claude" / "skills" / "impeccable").exists())


if __name__ == "__main__":
    unittest.main()
