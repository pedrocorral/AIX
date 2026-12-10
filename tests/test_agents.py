"""11. aix agents: the fixed list, names and aliases, only the selected agents' folders and pointer files, deselection
removes AIX files and keeps a person's, --agents at install, upgrade keeps the line, the checklist through a pty, every agent alone after install, replace-all and upgrade."""
import os, unittest
from helpers import Terminal, assert_healthy, config, install, previous_kit, project_cmd, temp_home, upgrade

FILES = {"claude": [".claude/skills/core-sdd-workflow", "CLAUDE.md"], "copilot": [".github/skills/core-sdd-workflow", ".github/copilot-instructions.md"],
         "cursor": [".cursor/skills/core-sdd-workflow", ".cursor/rules/aix.mdc"], "gemini": [".agents/skills/core-sdd-workflow", "GEMINI.md"],
         "opencode": [".opencode/skills/core-sdd-workflow"], "codex": [".agents/skills/core-sdd-workflow"]}


def present(project, agent):
    return [f for f in FILES[agent] if (project / f).exists()]


class AgentsSelection(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = self.home / "app"
        install(self.home, self.project)

    def test_default_is_all_and_list_changes_nothing(self):
        for agent in FILES:
            self.assertEqual(present(self.project, agent), FILES[agent], agent)
        out = project_cmd(self.project, self.home, "agents", "--list").stdout
        for name in ("claude", "copilot", "cursor", "gemini", "opencode", "codex"):
            self.assertIn(name, out)
        self.assertIn("all (no agents: line)", out)
        self.assertNotRegex(config(self.project), r"(?m)^agents:")

    def test_names_select_and_deselection_removes_aix_files(self):
        r = project_cmd(self.project, self.home, "agents", "claude", "vscode")
        self.assertIn("agents: ['claude', 'copilot']", r.stdout, "vscode is an alias of copilot")
        self.assertRegex(config(self.project), r"(?m)^agents: \[claude, copilot\]")
        for agent in ("claude", "copilot"):
            self.assertEqual(present(self.project, agent), FILES[agent], agent)
        for agent in ("cursor", "gemini", "opencode", "codex"):
            self.assertEqual(present(self.project, agent), [], f"{agent} files must be gone")
        self.assertFalse((self.project / ".cursor").exists(), "empty folders are removed")
        self.assertTrue((self.project / "AGENTS.md").exists())
        doctor = assert_healthy(self, self.project, self.home)
        self.assertIn("agents: claude, copilot", doctor)
        self.assertIn("for claude, copilot", project_cmd(self.project, self.home, "install").stdout)

    def test_codex_shares_the_agents_folder_with_gemini(self):
        """Codex reads .agents/skills (its repository skill scope) and AGENTS.md natively: no pointer file. The folder
        is linked once and stays while either agent is selected."""
        r = project_cmd(self.project, self.home, "agents", "codex")
        self.assertIn("agents: ['codex']", r.stdout)
        self.assertEqual(present(self.project, "codex"), FILES["codex"])
        self.assertFalse((self.project / "GEMINI.md").exists(), "the Gemini pointer goes, the shared folder stays")
        self.assertEqual(present(self.project, "claude"), [])
        out = project_cmd(self.project, self.home, "agents", "--list").stdout
        self.assertRegex(out, r"codex .*\[x\].*\.agents/skills \(AGENTS\.md read natively\)")
        project_cmd(self.project, self.home, "agents", "gemini", "codex")
        self.assertTrue((self.project / "GEMINI.md").exists())
        project_cmd(self.project, self.home, "agents", "claude", "gemini")
        doctor = project_cmd(self.project, self.home, "doctor", check=False).stdout
        self.assertNotIn("codex is not selected but AIX files remain", doctor, "the shared .agents/skills is gemini's while gemini is selected\n" + doctor)
        project_cmd(self.project, self.home, "agents", "claude")
        self.assertFalse((self.project / ".agents").exists(), "nobody selected reads it any more")
        self.assertIn("agents: ['codex']", project_cmd(self.project, self.home, "agents", "openai").stdout, "openai is an alias of codex")

    def test_a_persons_pointer_file_is_never_removed(self):
        gem = self.project / "GEMINI.md"
        gem.write_text("My own Gemini notes.\n", encoding="utf-8")
        project_cmd(self.project, self.home, "agents", "claude")
        self.assertTrue(gem.exists())
        self.assertEqual(gem.read_text(encoding="utf-8"), "My own Gemini notes.\n")
        self.assertFalse((self.project / ".agents").exists(), "the links go, the person's file stays")

    def test_all_restores_everything(self):
        project_cmd(self.project, self.home, "agents", "cursor")
        project_cmd(self.project, self.home, "agents", "all")
        self.assertNotRegex(config(self.project), r"(?m)^agents:")
        for agent in FILES:
            self.assertEqual(present(self.project, agent), FILES[agent], agent)
        assert_healthy(self, self.project, self.home)

    def test_rendered_instructions_follow_the_selection(self):
        project_cmd(self.project, self.home, "agents", "cursor")
        project_cmd(self.project, self.home, "instructions", "enable", "aix/languages/rust")
        self.assertTrue((self.project / ".cursor" / "rules" / "aix-languages-rust.mdc").exists())
        self.assertFalse((self.project / ".github" / "instructions").exists(), "no Copilot files for a Cursor-only project")
        project_cmd(self.project, self.home, "agents", "copilot")
        self.assertTrue((self.project / ".github" / "instructions" / "aix-languages-rust.instructions.md").exists())
        self.assertFalse((self.project / ".cursor").exists())
        assert_healthy(self, self.project, self.home)

    def test_skills_commands_respect_the_selection(self):
        project_cmd(self.project, self.home, "agents", "claude")
        project_cmd(self.project, self.home, "skills", "disable", "core-find-doc")
        project_cmd(self.project, self.home, "skills", "enable", "core-find-doc")
        self.assertTrue((self.project / ".claude" / "skills" / "core-find-doc").exists())
        self.assertFalse((self.project / ".github").exists())
        info = project_cmd(self.project, self.home, "skills", "info", "core-find-doc").stdout
        self.assertIn("installed:   claude", info)

    def test_unknown_name_fails(self):
        r = project_cmd(self.project, self.home, "agents", "emacs", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown agent", r.stdout + r.stderr)


class AgentsAtInstallAndUpgrade(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)

    def test_install_with_agents_flag(self):
        project = self.home / "app"
        r = install(self.home, project, "--agents", "cursor,opencode")
        self.assertIn("for cursor, opencode", r.stdout)
        self.assertRegex(config(project), r"(?m)^agents: \[cursor, opencode\]")
        for agent in ("claude", "copilot", "gemini"):
            self.assertEqual(present(project, agent), [], agent)
        self.assertFalse((project / "CLAUDE.md").exists() or (project / "GEMINI.md").exists())
        assert_healthy(self, project, self.home)

    def test_install_without_terminal_equips_all_and_says_so(self):
        project = self.home / "app"
        r = install(self.home, project)
        self.assertIn("no terminal to ask: all agents are equipped", r.stdout)
        self.assertTrue((project / "GEMINI.md").exists())

    def test_upgrade_keeps_the_selection_and_adds_no_pointer_back(self):
        prev = previous_kit(self, self.home)
        project = self.home / "app"
        install(self.home, project, kit=prev)
        upgrade(project, self.home)  # first: bring the CLI to this version
        project_cmd(project, self.home, "agents", "claude")
        self.assertFalse((project / "GEMINI.md").exists())
        upgrade(project, self.home)
        self.assertRegex(config(project), r"(?m)^agents: \[claude\]")
        self.assertFalse((project / "GEMINI.md").exists(), "upgrade must not re-add a deselected agent's pointer")
        self.assertTrue((project / "CLAUDE.md").exists())
        assert_healthy(self, project, self.home)

    @unittest.skipIf(os.name == "nt", "curses checklist: Linux/macOS only")
    def test_checklist_through_a_pseudo_terminal(self):
        """Select all (a), untick the first row (claude), apply: agents = everything but claude."""
        project = self.home / "app"
        install(self.home, project)
        term = Terminal(project, self.home, ["agents"], {"LINES": "24", "COLUMNS": "120"})
        term.read(1.5)
        for key in (b"a", b" ", b"\r"):
            term.send(key)
        term.read(2.0)
        self.assertIn(b"add them to .gitignore? [y/N]", term.out, "the .gitignore question follows the selection")
        term.send(b"n\n", 1.5)
        term.wait()
        self.assertIn("which agents does this project equip", term.plain())
        self.assertRegex(config(project), r"(?m)^agents: \[copilot, cursor, gemini, opencode, codex\]")
        self.assertFalse((project / "CLAUDE.md").exists())
        self.assertFalse((project / ".gitignore").exists(), "answered n")



class OnlyTheSelectedAgent(unittest.TestCase):
    """For EVERY agent in the agents table: a project that selects that agent alone holds no AIX file of any other agent,
    after install, after an install that replaces the existing files, after upgrade, and after any of these on a project
    an older release filled with every agent. A new agent in the table is covered here without a line more."""
    def setUp(self):
        import sys
        from helpers import KIT
        sys.path.insert(0, str(KIT / ".aix" / "scripts"))
        import agents
        self.AGENTS = agents.AGENTS

    def paths_of(self, name) -> set:
        """What AIX writes for one agent: its skills folder, pointer files and rendered aix-* files (as patterns)."""
        a = self.AGENTS[name]
        return {a["skills"], *a["pointers"], *(f"{d}/aix-*" for d in a["rendered"])} - {None, ""}

    def others(self, project, name):
        """AIX files of the other agents that exist; a folder another agent shares with this one is this one's too."""
        theirs = set().union(*(self.paths_of(n) for n in self.AGENTS if n != name)) - self.paths_of(name)
        return sorted(p for p in theirs if any(project.glob(p)))

    def test_every_agent_alone(self):
        for name in self.AGENTS:
            with self.subTest(agent=name):
                home = temp_home(self); project = home / "repo"
                install(home, project, "--agents", name, "--yes")
                self.assertEqual(self.others(project, name), [], "install")
                project_cmd(project, home, "install", "--into", ".", "--replace-all")   # no --agents: the choice is kept
                self.assertIn(f"agents: [{name}]", config(project))
                self.assertEqual(self.others(project, name), [], "install --replace-all")
                upgrade(project, home)
                self.assertEqual(self.others(project, name), [], "upgrade")

    def test_files_left_for_other_agents_go_at_the_next_apply(self):
        for name in self.AGENTS:
            with self.subTest(agent=name):
                home = temp_home(self); project = home / "repo"
                install(home, project, "--agents", "all", "--yes")   # as an older release left it: every agent
                cfg = project / ".aix" / "config.yaml"
                cfg.write_text(cfg.read_text(encoding="utf-8") + f"agents: [{name}]\n", encoding="utf-8")   # "all" writes no line
                self.assertNotEqual(self.others(project, name), [])
                upgrade(project, home)
                self.assertEqual(self.others(project, name), [], "the files of the agents not selected are gone")

if __name__ == "__main__":
    unittest.main()
