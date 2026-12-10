"""1. The checkout itself: install, doctor, validate, the graph gate on the scripts, the built-in selftests."""
import unittest
from helpers import KIT, LAUNCHER_NAME, install, run, temp_home


class KitSelfChecks(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)

    def test_install_doctor_validate(self):
        run(["install"], cwd=KIT, home=self.home)
        d = run(["doctor"], cwd=KIT, home=self.home)
        self.assertIn("installation healthy", d.stdout)
        v = run(["docs", "validate"], cwd=KIT, home=self.home)
        self.assertIn("0 errors", v.stdout)

    def test_scripts_pass_the_graph_gate(self):
        r = run(["code", "graph", ".aix/scripts", "--gate"], cwd=KIT, home=self.home, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("GATE PASSED", r.stdout)

    def test_selftests(self):
        for tool in (["code", "graph"], ["code", "style"], ["code", "stats"]):
            r = run([*tool, "--selftest"], cwd=KIT, home=self.home, check=False)
            self.assertEqual(r.returncode, 0, f"{' '.join(tool)} --selftest\n{r.stdout}{r.stderr}")

    def test_guide(self):
        toc = run(["guide"], cwd=KIT, home=self.home).stdout
        for key in ("start", "concepts", "install", "agents", "skills", "instructions", "organisation", "docs", "code", "maintain", "reference"):
            self.assertIn(key, toc)
        one = run(["guide", "skills"], cwd=KIT, home=self.home).stdout
        self.assertIn("# 5. Skills", one)
        self.assertNotIn("id: META-GUIDE", one, "front matter is stripped")
        self.assertEqual(run(["guide", "5"], cwd=KIT, home=self.home).stdout, one)
        everything = run(["guide", "--all"], cwd=KIT, home=self.home).stdout
        self.assertIn("# 1. Start here", everything)
        self.assertIn("# 11. Command reference", everything)
        r = run(["guide", "nope"], cwd=KIT, home=self.home, check=False)
        self.assertNotEqual(r.returncode, 0)
        project = self.home / "app"
        from helpers import install, project_cmd
        install(self.home, project)
        self.assertIn("# 4. Agents", project_cmd(project, self.home, "guide", "agents").stdout, "the guide travels with the project")

    def test_help_and_version(self):
        self.assertIn("AIX", run(["version"], cwd=KIT, home=self.home).stdout)
        for topic in ("install", "upgrade", "instructions", "profile", "code find", "skills"):
            self.assertIn("aix", run(["help", topic], cwd=KIT, home=self.home).stdout, topic)



class HandOff(unittest.TestCase):
    """`aix` in a project runs that project's copy; the copy it starts never starts another (2.23.27: on Windows a
    folder reached by a second name, such as a short 8.3 name, made every copy start one more, without end)."""
    def test_a_copy_handed_a_command_never_hands_it_on(self):
        home = temp_home(self); a = home / "a"; b = home / "b"
        install(home, a); install(home, b)
        from_a = a / ".aix" / "bin" / LAUNCHER_NAME
        self.assertIn("(this project's copy)", run(["version"], cwd=b, home=home, launcher=from_a).stdout, "a's copy hands the command to b's")
        self.assertIn("(this project's copy)", run(["version"], cwd=b, home=home, extra_env={"AIX_HANDED_OFF": "1"}, launcher=b / ".aix" / "bin" / LAUNCHER_NAME).stdout, "the copy of the project itself runs it")
        r = run(["version"], cwd=b, home=home, extra_env={"AIX_HANDED_OFF": "1"}, launcher=from_a, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stopped instead of starting another copy", r.stderr)


class NoInput(unittest.TestCase):
    """A question with nothing to read is no answer (Windows reports NUL, its empty input, as a terminal)."""
    def test_ask_returns_the_default_at_end_of_input(self):
        import subprocess, sys
        code = f"import sys; sys.path.insert(0, {str(KIT / '.aix' / 'scripts')!r}); import answer; print(repr(answer.ask('q? ')), repr(answer.ask('q? ', None)))"
        r = subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.stdout.split()[-2:], ["''", "None"], r.stdout + r.stderr)

if __name__ == "__main__":
    unittest.main()
