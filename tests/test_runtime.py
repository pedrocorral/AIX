"""The Python that runs: runtime.working_python() passes over a python3 that is on PATH and runs nothing (on Windows,
the Microsoft Store shortcut) and takes python."""
import subprocess, sys, unittest
from unittest import mock
from helpers import KIT

sys.path.insert(0, str(KIT / ".aix" / "scripts"))
import runtime  # noqa: E402


def _path(name):
    return f"/bin/{name}"


class WorkingPython(unittest.TestCase):
    def _found(self, answers):
        """answers: command name -> its `--version` output, or an exception it raises."""
        def run(cmd, **_):
            out = answers[cmd[0].rsplit("/", 1)[-1]]
            if isinstance(out, BaseException):
                raise out
            return subprocess.CompletedProcess(cmd, 9009 if not out else 0, stdout=out, stderr="")
        with mock.patch.object(runtime.shutil, "which", _path), mock.patch.object(runtime.subprocess, "run", run):
            return runtime.working_python()

    def test_a_python3_that_prints_nothing_is_passed_over(self):
        self.assertEqual(self._found({"python3": "", "python": "Python 3.13.1\n"}), ("python", (3, 13)))

    def test_a_python3_that_cannot_start_is_passed_over(self):
        self.assertEqual(self._found({"python3": OSError("cannot run"), "python": "Python 3.12.0\n"}), ("python", (3, 12)))

    def test_a_working_python3_comes_first(self):
        self.assertEqual(self._found({"python3": "Python 3.11.4\n", "python": "Python 3.13.1\n"}), ("python3", (3, 11)))

    def test_none_that_runs(self):
        self.assertIsNone(self._found({"python3": "", "python": subprocess.TimeoutExpired("python", 10)}))


if __name__ == "__main__":
    unittest.main()
