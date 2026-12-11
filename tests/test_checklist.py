"""The terminal checklist (`aix code find`, `aix agents`, `aix code isolations --review`) on every system: no curses
(Windows Python has none), Windows keys through msvcrt, Linux/macOS keys through the terminal, the screen as drawn,
plain prompts where no terminal can be set up."""
import os, sys, unittest
from unittest import mock
from helpers import KIT

sys.path.insert(0, str(KIT / ".aix" / "scripts"))
import checklist  # noqa: E402


def rows():
    return [{"name": n, "on": on} for n, on in (("alpha", True), ("beta", True), ("gamma", False))]


def describe(r):
    return "1 python", "-", "new" if r["on"] else "not selected"


class Keys:
    """Keys as either reader returns them: 'up', 'down', 'esc' or the character."""
    def __init__(self, *keys):
        self.keys = list(keys)

    def read(self):
        return self.keys.pop(0)


class Browse(unittest.TestCase):
    def browse(self, *keys):
        drawn = []
        with mock.patch.object(checklist, "_write", drawn.append), mock.patch.dict(os.environ, {"COLUMNS": "100", "LINES": "12"}):
            result = checklist._browse(checklist._Screen(rows(), "Pick", describe, "paths.code_roots"), Keys(*keys))
        return result, drawn

    def test_move_toggle_apply(self):
        self.assertEqual(self.browse("down", " ", "\r")[0], ["alpha"])

    def test_vi_keys_all_and_newline_as_enter(self):
        self.assertEqual(self.browse("j", "k", "n", "a", "\n")[0], ["alpha", "beta", "gamma"])

    def test_cancel(self):
        self.assertIsNone(self.browse("esc")[0])
        self.assertIsNone(self.browse("q")[0])

    def test_the_screen(self):
        frame = self.browse("\r")[1][0]
        self.assertTrue(frame.startswith("\x1b[H\x1b[2J"))
        lines = frame.split("\r\n")
        self.assertEqual(len(lines), 12, "one line per terminal row")
        self.assertIn("Pick", lines[0]); self.assertIn("space toggle", lines[1])
        self.assertIn("\x1b[7;32m  [x] alpha", lines[3], "the cursor row in reverse, a new folder in green")
        self.assertIn("[ ] gamma", lines[5])
        self.assertIn("2 of 3 selected -> paths.code_roots", lines[-1])


class WindowsKeys(unittest.TestCase):
    """msvcrt sends arrows as two characters: a prefix (\\x00 or \\xe0) and a letter."""
    def test_arrows_and_keys(self):
        keys = object.__new__(checklist._WindowsKeys)
        typed = iter(["\xe0", "P", "\x00", "H", " ", "\r", "\x1b", "\xe0", "M"])
        keys.msvcrt = mock.Mock(getwch=lambda: next(typed))
        self.assertEqual([keys.read() for _ in range(6)], ["down", "up", " ", "\r", "esc", ""])

    def test_ctrl_c_stops(self):
        keys = object.__new__(checklist._WindowsKeys)
        keys.msvcrt = mock.Mock(getwch=lambda: "\x03")
        with self.assertRaises(KeyboardInterrupt):
            keys.read()


@unittest.skipIf(os.name == "nt", "a pipe as the terminal's input: select() takes no pipes on Windows")
class PosixKeys(unittest.TestCase):
    def test_arrows_escape_and_keys(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r); self.addCleanup(os.close, w)
        keys = object.__new__(checklist._PosixKeys)
        keys.fd = r
        os.write(w, b"\x1b[B\x1bOAj")
        self.assertEqual([keys.read() for _ in range(3)], ["down", "up", "j"])
        os.write(w, b"\x1b")
        self.assertEqual(keys.read(), "esc", "Escape alone, nothing after it")


class NoTerminal(unittest.TestCase):
    def test_plain_prompts_when_no_terminal_can_be_set_up(self):
        answers = iter(["", "n", "y"])
        with mock.patch.object(checklist, "_keys", side_effect=OSError("no console")), \
                mock.patch.object(checklist, "ask", lambda q: next(answers)), mock.patch("builtins.print"):
            self.assertEqual(checklist.checklist(rows(), "Pick", describe, "f"), ["alpha", "gamma"])

    def test_no_curses_anywhere(self):
        scripts = KIT / ".aix" / "scripts"
        users = [p.name for p in scripts.glob("*.py") if "import curses" in p.read_text(encoding="utf-8")]
        self.assertEqual(users, [], "Python on Windows has no curses: the checklist must not need it")


if __name__ == "__main__":
    unittest.main()
