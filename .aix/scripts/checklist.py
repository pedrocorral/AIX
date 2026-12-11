#!/usr/bin/env python3
"""The terminal checklist shared by `aix code find`, `aix agents` and `aix code isolations --review`: one screen for
every system, drawn with terminal escape codes; keys read through termios (Linux, macOS) or msvcrt (Windows). Python's
curses is not part of Python on Windows, so nothing here uses it. Plain y/N prompts where the input is not a terminal
or the terminal cannot be set up."""
import os, shutil, sys
from answer import ask

HELP = "  space toggle · a all · n none · ↑↓/jk move · Enter apply · q cancel"
GREEN, YELLOW, RED, CYAN, BOLD, DIM, REVERSE = "32", "33", "31", "36", "1", "2", "7"


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty() and not os.environ.get("CI")


def checklist(rows, title, describe_row, footer):
    """Toggle rows; return the selected names, or None when cancelled. describe_row(row) -> three column strings."""
    try:
        keys = _keys()
    except (ImportError, OSError):
        return prompt_list(rows, describe_row)
    with keys:
        return _browse(_Screen(rows, title, describe_row, footer), keys)


def prompt_list(rows, describe_row):
    out = []
    for r in rows:
        a, b, status = describe_row(r)
        ans = ask(f"  {r['name']:24s} {a:22s} {b:15s} {status:22s} keep? [{'Y/n' if r['on'] else 'y/N'}] ").lower()
        if ans in ("y", "yes") or (not ans and r["on"]):
            out.append(r["name"])
    return out


def _keys():
    if os.name == "nt":
        return _WindowsKeys()
    return _PosixKeys()


class _PosixKeys:
    """Single keys without echo while the checklist is open; the terminal as it was afterwards."""
    def __init__(self):
        import termios
        self.fd, self.termios = sys.stdin.fileno(), termios
        try:
            self.saved = termios.tcgetattr(self.fd)
        except termios.error as e:   # stdin is no terminal
            raise OSError(str(e)) from e

    def __enter__(self):
        import tty
        tty.setcbreak(self.fd)
        _screen_on()
        return self

    def __exit__(self, *_):
        _screen_off()
        self.termios.tcsetattr(self.fd, self.termios.TCSADRAIN, self.saved)

    def read(self) -> str:
        import select
        k = os.read(self.fd, 1).decode(errors="replace")
        if k != "\x1b":
            return k
        rest = ""
        while select.select([self.fd], [], [], 0.05)[0] and len(rest) < 2:
            rest += os.read(self.fd, 1).decode(errors="replace")
        return {"[A": "up", "OA": "up", "[B": "down", "OB": "down"}.get(rest, "esc" if not rest else "")


class _WindowsKeys:
    """msvcrt keys; escape codes switched on for this console (Windows 10 and later) while the checklist is open."""
    VT = 0x0004   # ENABLE_VIRTUAL_TERMINAL_PROCESSING

    def __init__(self):
        import ctypes, msvcrt
        self.msvcrt, self.kernel = msvcrt, ctypes.windll.kernel32
        self.out, self.mode = self.kernel.GetStdHandle(-11), ctypes.c_uint32()
        if not self.kernel.GetConsoleMode(self.out, ctypes.byref(self.mode)) or \
                not self.kernel.SetConsoleMode(self.out, self.mode.value | self.VT):
            raise OSError("this console does not take escape codes")

    def __enter__(self):
        _screen_on()
        return self

    def __exit__(self, *_):
        _screen_off()
        self.kernel.SetConsoleMode(self.out, self.mode.value)

    def read(self) -> str:
        k = self.msvcrt.getwch()
        if k in ("\x00", "\xe0"):
            return {"H": "up", "P": "down"}.get(self.msvcrt.getwch(), "")
        if k == "\x03":
            raise KeyboardInterrupt
        return "esc" if k == "\x1b" else k


def _write(text: str):
    sys.stdout.write(text)
    sys.stdout.flush()


def _screen_on():
    _write("\x1b[?1049h\x1b[?25l")   # the alternate screen, cursor hidden: the shell's screen comes back untouched


def _screen_off():
    _write("\x1b[?25h\x1b[?1049l")


def _paint(text: str, width: int, *codes: str) -> str:
    text = text[:max(width - 1, 0)]
    return f"\x1b[{';'.join(codes)}m{text}\x1b[0m" if codes else text


def _colour(status: str):
    if status in ("new", "detected"):
        return (GREEN,)
    if "not found" in status or status == "not selected":
        return (RED,)
    return (YELLOW,) if "no code" in status else ()


class _Screen:
    """The checklist's screen: rows, how to describe one, the title and footer, the cursor and the scroll offset."""
    def __init__(self, rows, title, describe_row, footer):
        self.rows, self.title, self.describe_row, self.footer = rows, title, describe_row, footer
        self.cur, self.top = 0, 0

    def scroll(self, body: int):
        if self.cur < self.top:
            self.top = self.cur
        elif self.cur >= self.top + body:
            self.top = self.cur - body + 1

    def line(self, r) -> str:
        a, b, status = self.describe_row(r)
        return f"  {'[x]' if r['on'] else '[ ]'} {r['name']:<26.26s} {a:<24.24s} {b:<15.15s} {status}"

    def frame(self) -> str:
        w, h = shutil.get_terminal_size()
        body = max(h - 4, 1)
        self.scroll(body)
        out = [_paint(f" {self.title}", w, BOLD), _paint(HELP, w, CYAN), ""]
        for i, r in enumerate(self.rows[self.top:self.top + body]):
            here = (REVERSE,) if self.top + i == self.cur else ()
            out.append(_paint(self.line(r).ljust(w - 1), w, *here, *_colour(self.describe_row(r)[2])))
        out += [""] * (h - 1 - len(out))
        on = sum(1 for r in self.rows if r["on"])
        out.append(_paint(f"  {on} of {len(self.rows)} selected -> {self.footer}", w, DIM))
        return "\x1b[H\x1b[2J" + "\r\n".join(out)


def handle_key(k: str, rows, cur: int):
    """(new cursor, result): result is None while browsing, a list on Enter, False on cancel."""
    if k in ("up", "k"):
        return max(0, cur - 1), None
    if k in ("down", "j"):
        return min(len(rows) - 1, cur + 1), None
    if k == " ":
        rows[cur]["on"] = not rows[cur]["on"]
    elif k in ("a", "n"):
        for r in rows:
            r["on"] = k == "a"
    elif k in ("\r", "\n"):
        return cur, [r["name"] for r in rows if r["on"]]
    elif k in ("esc", "q"):
        return cur, False
    return cur, None


def _browse(s: _Screen, keys):
    while True:
        _write(s.frame())
        s.cur, result = handle_key(keys.read(), s.rows, s.cur)
        if result is not None:
            return result or None
