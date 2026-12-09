"""10. aix self-install: the link in ~/.local/bin, the PATH line in the shell profiles, idempotence, foreign files,
stale links, dry run, refusal from a project's copy, the `install aix` alias, `aix version` inside a project."""
import os, subprocess, sys, unittest
from helpers import KIT, LAUNCHER, LAUNCHER_NAME, install, run, temp_home

BASH = {"SHELL": "/bin/bash"}


class WindowsWrapper(unittest.TestCase):
    """The bytes of aix.cmd: cmd.exe reads a batch file in the console's code page, never in UTF-8."""
    HOME = r"C:\Users\Göran"
    ENV = {"LOCALAPPDATA": HOME + r"\AppData\Local", "USERPROFILE": HOME}

    def wrapper(self, launcher: str, codec: str = "cp850") -> bytes:
        code = "import sys; sys.path.insert(0, sys.argv[1]); import selfinstall; out = selfinstall.windows_wrapper(sys.argv[2], dict(a.split('=', 1) for a in sys.argv[4:]), sys.argv[3]); sys.stdout.buffer.write(b'NONE' if out is None else out)"
        env = [f"{k}={v}" for k, v in self.ENV.items()]
        return subprocess.run([sys.executable, "-c", code, str(KIT / ".aix" / "scripts"), launcher, codec, *env], capture_output=True, check=True).stdout

    def test_a_user_folder_outside_ascii_is_written_as_its_variable(self):
        out = self.wrapper(self.ENV["LOCALAPPDATA"] + r"\aix\kit\.aix\bin\aix.cmd")
        self.assertEqual(out, b'@echo off\r\nrem # added by aix self-install\r\n"%LOCALAPPDATA%\\aix\\kit\\.aix\\bin\\aix.cmd" %*\r\n')
        self.assertIn(b'"%USERPROFILE%\\src\\50%% off\\.aix\\bin\\aix.cmd"', self.wrapper(self.HOME + r"\src\50% off\.aix\bin\aix.cmd"), "a literal % is doubled")

    def test_a_path_no_variable_covers_is_in_the_console_code_page(self):
        elsewhere = r"D:\Kod\Göran\.aix\bin\aix.cmd"
        self.assertIn("Göran".encode("cp850"), self.wrapper(elsewhere))
        self.assertNotIn("Göran".encode("utf-8"), self.wrapper(elsewhere))
        self.assertEqual(self.wrapper(r"D:\код\.aix\bin\aix.cmd"), b"NONE", "cp850 cannot write Cyrillic and no batch file can name the path: no wrapper")
        self.assertEqual(self.wrapper(r"D:\код\.aix\bin\aix.cmd", "no-such-codec"), b"NONE")

    def test_the_person_is_told_to_move_a_clone_no_batch_file_can_name(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import selfinstall; print(selfinstall.unwritable(sys.argv[2]))"
        said = subprocess.run([sys.executable, "-c", code, str(KIT / ".aix" / "scripts"), r"D:\код\aix"], capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"}, check=True).stdout
        for part in ("link    FAILED: D:\\код\\aix has letters this Windows cannot write in a .cmd file", "Move the AIX folder", "No link was written"):
            self.assertIn(part, said)


class WindowsUserPath(unittest.TestCase):
    """The value written to HKCU\\Environment Path: the folder appended once, the other entries as they were."""
    def setUp(self):
        sys.path.insert(0, str(KIT / ".aix" / "scripts"))
        import winpath
        self.with_folder = winpath.with_folder

    def test_an_absent_or_empty_path_becomes_the_folder(self):
        self.assertEqual(self.with_folder(None, r"C:\u\aix\bin"), r"C:\u\aix\bin")
        self.assertEqual(self.with_folder("", r"C:\u\aix\bin"), r"C:\u\aix\bin")
        self.assertEqual(self.with_folder(";", r"C:\u\aix\bin"), r"C:\u\aix\bin")

    def test_appended_once_variables_kept(self):
        value = r"%USERPROFILE%\AppData\Local\Microsoft\WindowsApps;%JAVA_HOME%\bin;"
        self.assertEqual(self.with_folder(value, r"C:\u\aix\bin"), value.rstrip(";") + r";C:\u\aix\bin")
        self.assertIsNone(self.with_folder(value + r"C:\u\aix\bin", r"C:\u\aix\bin"))
        self.assertIsNone(self.with_folder(value + "C:\\u\\aix\\bin\\", r"C:\u\aix\bin"), "a trailing separator is the same folder")


@unittest.skipIf(os.name == "nt", "POSIX link and profile logic; Windows is covered by CI once it runs there")
class SelfInstall(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.bin = self.home / ".local" / "bin"
        self.link = self.bin / "aix"

    def test_creates_link_and_profile_line(self):
        (self.home / ".bashrc").write_text("# my rc\n", encoding="utf-8")
        r = run(["self-install"], cwd=KIT, home=self.home, extra_env=BASH)
        self.assertTrue(self.link.is_symlink() and self.link.resolve() == LAUNCHER.resolve(), r.stdout)
        rc = (self.home / ".bashrc").read_text(encoding="utf-8")
        self.assertIn("# added by aix self-install", rc)
        self.assertIn('export PATH="$HOME/.local/bin:$PATH"', rc)
        self.assertIn("PATH changed: open a new terminal", r.stdout)
        self.assertIn("verify  `aix version` -> AIX", r.stdout)

    def test_idempotent(self):
        run(["self-install"], cwd=KIT, home=self.home, extra_env=BASH)
        r = run(["self-install"], cwd=KIT, home=self.home, extra_env=BASH)
        self.assertIn("already points to this clone", r.stdout)
        self.assertIn("already has the line", r.stdout)
        self.assertEqual((self.home / ".bashrc").read_text(encoding="utf-8").count("added by aix self-install"), 1)

    def test_every_shell_profile_found_gets_the_line(self):
        (self.home / ".zshrc").write_text("", encoding="utf-8")
        (self.home / ".config" / "fish").mkdir(parents=True)
        (self.home / ".config" / "fish" / "config.fish").write_text("", encoding="utf-8")
        run(["self-install"], cwd=KIT, home=self.home, extra_env={"SHELL": "/usr/bin/zsh"})
        self.assertIn("export PATH", (self.home / ".zshrc").read_text(encoding="utf-8"))
        self.assertIn("fish_add_path -g $HOME/.local/bin", (self.home / ".config" / "fish" / "config.fish").read_text(encoding="utf-8"))
        self.assertFalse((self.home / ".bashrc").exists(), "no bash profile is invented for a zsh user")

    def test_no_profile_edit_when_already_on_path(self):
        self.bin.mkdir(parents=True)
        (self.home / ".bashrc").write_text("# rc\n", encoding="utf-8")
        r = run(["self-install"], cwd=KIT, home=self.home, extra_env={**BASH, "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}"})
        self.assertIn("is already on PATH", r.stdout)
        self.assertNotIn("aix self-install", (self.home / ".bashrc").read_text(encoding="utf-8"))
        self.assertIn("`aix` works from any terminal", r.stdout)

    def test_foreign_file_is_kept_and_stale_link_replaced(self):
        self.bin.mkdir(parents=True)
        self.link.write_text("#!/bin/sh\necho other tool\n", encoding="utf-8")
        r = run(["self-install", "--no-profile"], cwd=KIT, home=self.home, extra_env=BASH)
        self.assertIn("moved to", r.stdout)
        self.assertTrue((self.bin / "aix.bak").exists())
        self.assertTrue(self.link.is_symlink())
        self.link.unlink()
        self.link.symlink_to(self.home / "nowhere" / "aix")
        r = run(["self-install", "--no-profile"], cwd=KIT, home=self.home, extra_env=BASH)
        self.assertIn("pointed elsewhere", r.stdout)
        self.assertEqual(self.link.resolve(), LAUNCHER.resolve())

    def test_dry_run_writes_nothing(self):
        (self.home / ".bashrc").write_text("# rc\n", encoding="utf-8")
        r = run(["self-install", "--dry-run"], cwd=KIT, home=self.home, extra_env=BASH)
        self.assertIn("dry run", r.stdout)
        self.assertIn("mkdir", r.stdout)
        self.assertFalse(self.bin.exists())
        self.assertEqual((self.home / ".bashrc").read_text(encoding="utf-8"), "# rc\n")

    def test_install_aix_alias_and_refusal_from_a_project(self):
        r = run(["install", "aix", "--dry-run"], cwd=KIT, home=self.home, extra_env=BASH)
        self.assertIn("aix self-install", r.stdout)
        project = self.home / "app"
        install(self.home, project)
        r = run(["self-install"], cwd=project, home=self.home, launcher=project / ".aix" / "bin" / LAUNCHER_NAME, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("project's copy", r.stdout + r.stderr)

    def test_version_inside_a_project_names_both_copies(self):
        run(["self-install", "--no-profile"], cwd=KIT, home=self.home, extra_env=BASH)
        project = self.home / "app"
        install(self.home, project)
        path = f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}"
        r = run(["version"], cwd=project, home=self.home, extra_env={"PATH": path})
        self.assertIn("(this project's copy)", r.stdout)
        self.assertIn("kit on PATH:", r.stdout)
        self.assertNotIn("aix upgrade", r.stdout, "same version: no hint")
        cfg = project / ".aix" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("version: ", "version: 0.", 1), encoding="utf-8")
        r = run(["version"], cwd=project, home=self.home, extra_env={"PATH": path})
        self.assertIn("run `aix upgrade`", r.stdout)


if __name__ == "__main__":
    unittest.main()
