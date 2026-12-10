#!/usr/bin/env python3
"""aix self-install — make `aix` callable from any terminal, from this kit clone. Idempotent; safe to rerun.

  1. Python 3.9+ present (the launcher needs it).
  2. ~/.local/bin exists (created), and ~/.local/bin/aix is a symlink to this clone's launcher. A foreign file called
     aix there is kept as aix.bak; a stale or other-clone link is replaced; where symlinks are impossible a two-line
     wrapper script is written instead.
  3. ~/.local/bin is on PATH: one marked line appended to the profile of every shell found (~/.bashrc, ~/.zshrc,
     ~/.config/fish/config.fish; ~/.bash_profile or ~/.profile for login shells) unless the folder is already on
     PATH. Never twice (the marker is checked), never edits anything else.
  4. Verification: the `aix` that the new PATH resolves is this clone's launcher; a different one earlier on PATH is
     reported.
Windows: %LOCALAPPDATA%\\aix\\bin\\aix.cmd (a wrapper calling this clone's aix.cmd, its path through %LOCALAPPDATA% or
%USERPROFILE% so the file is ASCII whatever the user's name) and that folder added to the user PATH in the registry (winpath.py). --dry-run prints the plan; --no-profile skips step 3."""
import os, shutil, subprocess, sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
LAUNCHER = KIT / ".aix" / "bin" / ("aix.cmd" if os.name == "nt" else "aix")
MARK = "# added by aix self-install"
WINDOWS_HOMES = ("LOCALAPPDATA", "USERPROFILE")   # the longest first: the default clone is under the first


def home() -> Path:
    return Path(os.environ.get("HOME") or Path.home()) if os.name != "nt" else Path(os.environ.get("USERPROFILE") or Path.home())  # aix: accepted VUL-SECRET-001 the person's own HOME, SHELL and PATH decide where their link goes; nothing crosses a trust boundary


def bin_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or (home() / "AppData" / "Local")) / "aix" / "bin"  # aix: accepted VUL-SECRET-001 the person's own HOME, SHELL and PATH decide where their link goes; nothing crosses a trust boundary
    return home() / ".local" / "bin"


def on_path(folder: Path, path_env: str = None) -> bool:
    entries = (path_env if path_env is not None else os.environ.get("PATH", "")).split(os.pathsep)
    return any(e and Path(os.path.expanduser(e)).resolve() == folder.resolve() for e in entries if e)


def is_kit_clone() -> bool:
    return (KIT / "AIX-DEVELOPMENT.md").exists() and LAUNCHER.exists()


# ---- step 2: the link ---------------------------------------------------------------------------------------------

def link_state(link: Path):
    """'ok' | 'missing' | 'stale' (symlink elsewhere or broken, a wrapper an older release wrote) | 'foreign' (a real file) | 'wrapper' (our script)"""
    if link.is_symlink():
        try:
            return "ok" if link.resolve() == LAUNCHER.resolve() else "stale"
        except OSError:
            return "stale"
    return _file_state(link) if link.exists() else "missing"


def _file_state(link: Path) -> str:
    text = link.read_text(encoding="utf-8", errors="replace") if link.is_file() else ""
    if os.name == "nt" and MARK in text:   # ours: current, or one an older release wrote (a literal path in UTF-8)
        return "wrapper" if link.read_bytes() == windows_wrapper(str(LAUNCHER), os.environ) else "stale"
    return "wrapper" if MARK in text and str(LAUNCHER) in text else "foreign"


def _through_a_variable(launcher: str, environ) -> str:
    """The launcher's path for a batch file, its start written as the variable that holds it: the user's folder is
    where a name has letters outside ASCII, and cmd.exe expands a variable whatever the code page of the file."""
    literal = launcher.replace("%", "%%")
    for name in WINDOWS_HOMES:
        base = environ.get(name, "").rstrip("\\")
        if base and launcher.lower().startswith(base.lower() + "\\"):
            return f"%{name}%" + literal[len(base.replace("%", "%%")):]
    return literal


def windows_wrapper(launcher: str, environ, codec: str = "oem"):
    """The bytes of aix.cmd. cmd.exe reads a batch file in the console's code page, not in UTF-8: the file is ASCII
    when a variable can stand for the part of the path that is not; else it is in that code page; None for a path
    the code page cannot write (no batch file can name it: switching the page inside the file was tried and the
    lines after it were still read in the old one)."""
    text = "\r\n".join(["@echo off", f"rem {MARK}", f'"{_through_a_variable(launcher, environ)}" %*', ""])
    try:
        return text.encode("ascii" if text.isascii() else codec)
    except (UnicodeEncodeError, LookupError):
        return None


def _move_aside(link: Path, state: str, dry: bool, actions: list):
    """A foreign file is kept as .bak; a link elsewhere or an old wrapper is dropped."""
    if state == "foreign":
        actions.append(f"keep    {link} is not aix's: moved to {link}.bak")
        if not dry:
            shutil.move(str(link), str(link) + ".bak")
    elif state in ("stale", "wrapper"):
        actions.append(f"replace {link} pointed elsewhere")
        if not dry:
            link.unlink()


def _write_posix_link(link: Path, dry: bool, actions: list):
    actions.append(f"link    {link} -> {LAUNCHER}")
    if dry:
        return
    try:
        link.symlink_to(LAUNCHER)
    except OSError:
        link.write_text(f"#!/bin/sh\n{MARK}\nexec \"{LAUNCHER}\" \"$@\"\n", encoding="utf-8")
        link.chmod(0o755)
        actions[-1] = f"write   {link} (wrapper: this filesystem cannot symlink)"


def unwritable(kit: Path) -> str:
    """What to tell the person whose clone no batch file can name."""
    return (f"link    FAILED: {kit} has letters this Windows cannot write in a .cmd file.\n"
            "          Move the AIX folder to a path with plain letters (for example C:\\aix) or to your user folder,\n"
            "          then run `aix self-install` again. No link was written.")


def write_link(link: Path, dry: bool, actions: list) -> bool:
    """False when the link cannot be made: nothing is written then, and what is there stays."""
    state = link_state(link)
    if state == "ok" or (state == "wrapper" and os.name == "nt"):
        actions.append(f"link    {link} already points to this clone"); return True
    wrapper = windows_wrapper(str(LAUNCHER), os.environ) if os.name == "nt" else b""
    if wrapper is None:
        actions.append(unwritable(KIT)); return False
    _move_aside(link, state, dry, actions)
    if os.name != "nt":
        _write_posix_link(link, dry, actions); return True
    actions.append(f"write   {link} (wrapper calling {LAUNCHER})")
    if not dry:
        link.write_bytes(wrapper)
    return True


# ---- step 3: PATH ----------------------------------------------------------------------------------------------------

def _shells(home_dir: Path) -> dict:
    """Which shells this user has, by rc file or $SHELL; bash when nothing else is found."""
    shell = Path(os.environ.get("SHELL", "")).name  # aix: accepted VUL-SECRET-001 the person's own HOME, SHELL and PATH decide where their link goes; nothing crosses a trust boundary
    zsh = shell == "zsh" or (home_dir / ".zshrc").exists()
    fish = shell == "fish" or (home_dir / ".config" / "fish" / "config.fish").exists()
    return dict(zsh=zsh, fish=fish, bash=shell == "bash" or (home_dir / ".bashrc").exists() or not zsh)


def profile_files() -> list:
    """(file, line to append) for every shell this user has; login profiles on macOS where Terminal opens login shells."""
    home_dir = home()
    has = _shells(home_dir)
    posix = f'{MARK}\nexport PATH="$HOME/.local/bin:$PATH"\n'
    fish_line = f"{MARK}\nfish_add_path -g $HOME/.local/bin\n"
    candidates = [(has["zsh"], home_dir / ".zshrc", posix),
                  (has["bash"], home_dir / ".bashrc", posix),
                  (has["bash"] and sys.platform == "darwin", home_dir / ".bash_profile", posix),
                  (has["fish"], home_dir / ".config" / "fish" / "config.fish", fish_line),
                  ((home_dir / ".profile").exists(), home_dir / ".profile", posix)]
    return [(path, line) for wanted, path, line in candidates if wanted]


def extend_path(dry: bool, actions: list) -> bool:
    """Append the PATH line where it is missing. Returns True when a new terminal is needed."""
    folder = bin_dir()
    if on_path(folder):
        actions.append(f"path    {folder} is already on PATH"); return False
    if os.name == "nt":
        return extend_path_windows(folder, dry, actions)
    changed = False
    for f, line in profile_files():
        if f.exists() and MARK in f.read_text(encoding="utf-8", errors="replace"):
            actions.append(f"path    {f} already has the line"); continue
        actions.append(f"path    append to {f}: {line.strip().splitlines()[-1]}")
        changed = True
        if not dry:
            f.parent.mkdir(parents=True, exist_ok=True)
            with f.open("a", encoding="utf-8") as fh:
                fh.write(("\n" if f.exists() and f.stat().st_size and not f.read_text(encoding='utf-8', errors='replace').endswith("\n") else "") + line)
    return changed


def extend_path_windows(folder: Path, dry: bool, actions: list) -> bool:
    """Add folder to the user PATH in the registry. True: a new terminal is needed (this one was started before)."""
    import winpath
    actions.append(f"path    add {folder} to the user PATH (registry HKCU\\Environment)")
    if dry:
        return True
    try:
        written = winpath.add(str(folder))
    except OSError as e:
        actions[-1] += f"  FAILED: {e}. Add it by hand: Start > 'Edit environment variables for your account' > Path > New"
        return False
    if not written:
        actions[-1] = f"path    {folder} is in the user PATH already; this terminal was opened before it was added"
    elif not winpath.announce():
        actions[-1] += "  (Windows was not told: sign out and in if a new terminal does not find aix)"
    return True


# ---- step 4: verification ---------------------------------------------------------------------------------------------

def verify(actions: list) -> bool:
    folder = bin_dir()
    path = os.pathsep.join([str(folder), os.environ.get("PATH", "")])
    found = shutil.which("aix", path=path)
    if not found:
        actions.append("verify  FAILED: no aix found even with the link folder on PATH"); return False
    same = Path(found).resolve() == LAUNCHER.resolve() or (Path(found).is_file() and MARK in Path(found).read_text(encoding="utf-8", errors="replace"))  # aix: accepted VUL-SECRET-001 the person's own HOME, SHELL and PATH decide where their link goes; nothing crosses a trust boundary
    if not same:
        actions.append(f"verify  WARNING: another aix comes first on PATH: {found}. Remove it or put {folder} before it. A shell alias named aix hides ours too: `unalias aix`.")
        return False
    r = subprocess.run([found, "version"], capture_output=True, text=True, cwd=str(home()))
    ok = r.returncode == 0 and "AIX" in r.stdout
    actions.append(f"verify  `aix version` -> {r.stdout.strip() or r.stderr.strip()}" if ok else f"verify  FAILED: {r.stdout}{r.stderr}")
    return ok


# ---- command --------------------------------------------------------------------------------------------------------------

def python_ok(actions: list) -> bool:
    if sys.version_info < (3, 9):
        actions.append(f"python  {sys.version.split()[0]} is too old: AIX needs 3.9+"); return False
    actions.append(f"python  {sys.version.split()[0]} at {sys.executable}"); return True


def _closing_words(needs_new_shell: bool, ok: bool):
    if needs_new_shell:
        rc = "a new terminal" if os.name == "nt" else "a new terminal, or in this one: export PATH=\"$HOME/.local/bin:$PATH\""
        print(f"\nPATH changed: open {rc}. Then `aix version` from anywhere, `aix install --into <project>` to equip a project.")
    elif ok:
        print("\n`aix` works from any terminal. Next: `aix install --into <project>`; later `aix self-update` refreshes this clone.")
    else:
        print("\nsomething above needs a hand; `aix doctor` inside a project reports the same checks.")


def _ensure_bin_dir(folder: Path, dry: bool, actions: list):
    if folder.is_dir():
        return
    actions.append(f"mkdir   {folder}")
    if not dry:
        folder.mkdir(parents=True, exist_ok=True)


def _check_invocation(args):
    if any(a not in ("--dry-run", "--no-profile") for a in args):
        sys.exit("usage: aix self-install [--dry-run] [--no-profile]   (alias: aix install aix)")
    if not is_kit_clone():
        sys.exit(f"aix self-install: {KIT} is a project's copy of the kit, not a clone of AIX. Run it from the clone: "
                 "git clone <AIX repo> ~/AIX && ~/AIX/.aix/bin/aix self-install")


def _install(dry: bool, no_profile: bool, actions: list):
    """(all steps ok, a new shell is needed) after writing the link and extending PATH."""
    ok = python_ok(actions)
    folder = bin_dir()
    _ensure_bin_dir(folder, dry, actions)
    if not write_link(folder / ("aix.cmd" if os.name == "nt" else "aix"), dry, actions):
        return False, False   # no link: PATH is left as it is, there is nothing to verify
    needs_new_shell = False if no_profile else extend_path(dry, actions)
    if not dry:
        ok = verify(actions) and ok
    return ok, needs_new_shell


def main(args):
    """aix self-install [--dry-run] [--no-profile]: put `aix` on PATH from a clone of AIX."""
    _check_invocation(args)
    dry = "--dry-run" in args
    actions = []
    print(f"aix self-install — kit clone at {KIT}" + (" (dry run, nothing written)" if dry else ""))
    ok, needs_new_shell = _install(dry, "--no-profile" in args, actions)
    for a in actions:
        print("  " + a)
    if dry:
        return
    _closing_words(needs_new_shell, ok)
    sys.exit(0 if ok else 1)


# ---- self-update: three small units and the command -------------------------------------------------------------------

def is_git_clone(kit: Path) -> bool:
    return (kit / ".git").exists()


def kit_repo(kit: Path) -> str:
    """kit_repo: of the kit's .aix/config.yaml: where the kit comes from ("" when the line is absent)."""
    from yamlmini import parse_yaml
    return str(parse_yaml((kit / ".aix" / "config.yaml").read_text(encoding="utf-8")).get("kit_repo") or "")


def origin_note(kit: Path) -> str:
    """A note when the clone's origin is not kit_repo (an organisation moved the kit to its fork), with the command; else ""."""
    wanted = kit_repo(kit)
    now = subprocess.run(["git", "-C", str(kit), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    if not wanted or _same_repo(wanted, now):
        return ""
    return (f"note: this clone pulls from {now or '(no origin)'}; kit_repo: in .aix/config.yaml says {wanted}.\n"
            f"  To follow kit_repo: git -C \"{kit}\" remote set-url origin {wanted}")


def _same_repo(a: str, b: str) -> bool:
    """https://host/o/r(.git) and git@host:o/r(.git) name the same repository."""
    import re
    key = lambda u: re.sub(r"\.git$", "", re.sub(r"^(?:\w+://)?(?:[^@/]+@)?([^:/]+)[:/]", r"\1/", u.strip().rstrip("/"))).lower()
    return key(a) == key(b)


def git_pull(kit: Path):
    """Fast-forward the clone from its origin. Returns (ok, message); never raises."""
    if not shutil.which("git"):
        return False, "git is not installed"
    r = subprocess.run(["git", "-C", str(kit), "pull", "--ff-only", "-q"], capture_output=True, text=True)
    return r.returncode == 0, (r.stderr.strip() or r.stdout.strip())


def update_message(kit: Path, before: str, after: str) -> str:
    """What to tell the user after a pull: the versions, and the reminder to upgrade projects when they changed."""
    line = f"kit clone {kit}: {before} -> {after}"
    if before == after:
        return line + " (already current)"
    return line + "\nrun `aix upgrade` inside each project to bring it to this version (`aix upgrade --dry-run` shows the plan)"


def self_update(_args):
    """aix self-update: git pull --ff-only in the kit clone, then remind about aix upgrade."""
    if not is_kit_clone():
        sys.exit("aix self-update: not a kit clone; run it from the clone on PATH (aix self-install sets it up)")
    if not is_git_clone(KIT):
        sys.exit(f"aix self-update: {KIT} is not a git checkout; update it the way it was obtained")
    before = version_of(KIT)
    ok, message = git_pull(KIT)
    if not ok:
        sys.exit(f"aix self-update: git pull failed: {message}")
    print(update_message(KIT, before, version_of(KIT)))
    note = origin_note(KIT)
    if note:
        print(note)


def version_of(root: Path) -> str:
    import re
    m = re.search(r"^version:\s*([^\s#]+)", (root / ".aix" / "config.yaml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "?"


if __name__ == "__main__":
    main(sys.argv[1:])


def _test_patterns(args) -> list:
    """`agents layers` -> test_agents.py, test_layers.py; nothing -> every test file; --extended alone -> the extended one."""
    names = [a for a in args if not a.startswith("-")]
    if not names and "--extended" in args:
        return ["test_extended.py"]
    return [f"test_{n.removeprefix('test_').removesuffix('.py')}.py" for n in names] or ["test_*.py"]


def _test_env(args) -> dict:
    flags = {"--network": "AIX_TEST_NETWORK", "--extended": "AIX_TEST_EXTENDED", "--record": "AIX_TEST_RECORD"}
    return {**os.environ, **{var: "1" for flag, var in flags.items() if flag in args}}


def _run_tests(pattern: str, args) -> int:
    env = _test_env(args)
    verbose = [] if "-q" in args else ["-v"]
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(KIT / "tests"), "-p", pattern, *verbose]
    return subprocess.run(cmd, cwd=str(KIT), env=env).returncode


def self_test(args):
    """aix self-test [NAME...] [--network] [--extended [--record]] [-q]: the kit's own suite (tests/), from the clone.
    NAME = a file without the test_ prefix (agents, layers, ...); --network adds the registry downloads; --extended
    runs the code tools on real projects cloned into ~/.cache/aix/extended (--record accepts the numbers);
    -q hides the per-test lines."""
    if not is_kit_clone() or not (KIT / "tests").is_dir():
        sys.exit("aix self-test: run it from a clone of AIX (the one `aix self-install` set up); projects carry no tests")
    results = [_run_tests(pattern, args) for pattern in _test_patterns(args)]
    sys.exit(1 if any(results) else 0)
