#!/usr/bin/env python3
"""Third-party skills: `aix skills add|remove|update|registry|always|on-demand`.

Known skills live in .aix/skills/extern/registry.json (name -> GitHub repo + sub-path + evidence). `add` downloads the
repo tarball over HTTPS (no git needed), copies the skill folder to .aix/skills/extern/<name>/, records provenance in
.aix-source and links it into every runtime. `--always` also names it in AGENTS.md, .github/copilot-instructions.md,
.cursor/rules/aix.mdc and GEMINI.md so every session applies it.

Two kinds of entry. Without `class`, the skill keeps its bare name (caveman, ponytail): something the kit has no class
for. With `class` (e.g. "coach/grill-me"), the download is one more implementation of that kit class: its SKILL.md gets
`name: <class flat>`, `class:` and `id: "@owner/name"`, `add` selects it (config `use:`) and the runtimes see it as the
class folder (coach-grill-me); `aix skills use CLASS default` goes back to the kit's; `remove` drops the selection."""
import atexit, io, json, re, shutil, sys, tarfile, tempfile, urllib.request
from datetime import date
from pathlib import Path
from guard import checked

ROOT = Path(__file__).resolve().parents[2]
EXTERN = ROOT / ".aix" / "skills" / "extern"
REGISTRY = EXTERN / "registry.json"
AGENTS = ROOT / "AGENTS.md"
ALWAYS_HEADER = "## Always-on skills"
# file -> where that runtime finds the skill folder (Copilot reads .github/skills, Cursor .cursor/skills,
# Gemini CLI .agents/skills; Antigravity reads AGENTS.md itself)
ALWAYS_FILES = {
    ROOT / "AGENTS.md": "Apply these in every session, before anything else. Read `<your runtime's skills dir>/<name>/SKILL.md` (e.g. `.claude/skills/`, `.opencode/skills/`, `.agents/skills/`):",
    ROOT / ".github" / "copilot-instructions.md": "Apply these in every session, before anything else. Read `.github/skills/<name>/SKILL.md` first:",
    ROOT / ".cursor" / "rules" / "aix.mdc": "Apply these in every session, before anything else. Read `.cursor/skills/<name>/SKILL.md` first:",
    ROOT / "GEMINI.md": "Apply these in every session, before anything else. Read `.agents/skills/<name>/SKILL.md` first:",
}


@checked
def _entries(registry: dict) -> dict:
    return {k: v for k, v in registry.items() if not k.startswith("_")}


@checked
def _source(src: dict) -> dict:
    return src


def registry():
    return _entries(json.loads(REGISTRY.read_text(encoding="utf-8")))


def fetch_repo(repo: str):
    """Return (tarball, top folder) of the default branch: main, then master."""
    for branch in ("main", "master"):
        url = f"https://codeload.github.com/{repo}/tar.gz/refs/heads/{branch}"
        try:
            data = urllib.request.urlopen(url, timeout=60).read()  # aix: accepted VUL-INPUT-001 host fixed to codeload.github.com; repo and branch come from the kit's own registry.json (VUL-DEP-002)
        except Exception:
            continue
        tar = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
        return tar, tar.getnames()[0].split("/")[0]
    sys.exit(f"cannot download {repo} (tried main and master)")


def extract_subdir(tar, top: str, sub: str, dest: Path):
    prefix = f"{top}/{sub}/"
    members = [m for m in tar.getmembers() if m.name.startswith(prefix) and m.isfile()]
    if not members:
        sys.exit(f"{sub} not found in repository")
    for m in members:
        rel = Path(m.name[len(prefix):])
        if ".." in rel.parts:
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(tar.extractfile(m).read())
        if m.mode & 0o111:
            _make_executable(out)


def _make_executable(path: Path):
    """The archive says the file is executable (a skill's script): whoever may read it may run it. Only that bit is
    taken from the archive, never its owner, its other mode bits or its times."""
    try:
        mode = path.stat().st_mode
        path.chmod(mode | (mode & 0o444) >> 2)
    except OSError:
        pass   # a filesystem without modes (some mounts): the download is still complete


def fix_name(skill_md: Path, name: str):
    """Runtimes and `aix docs validate` require front-matter name == folder name."""
    t = skill_md.read_text(encoding="utf-8")
    t2 = re.sub(r"^name:.*$", lambda _: f"name: {name}", t, count=1, flags=re.M)
    if t2 != t:
        skill_md.write_text(t2, encoding="utf-8")


def fix_class(skill_md: Path, cls: str, iid: str):
    """Make a downloaded skill an implementation of a kit class: name = class flat name, class:, id: in the front matter."""
    t = skill_md.read_text(encoding="utf-8")
    t = re.sub(r"^(class|id):.*\n", "", t, flags=re.M)
    t = re.sub(r"^name:.*$", lambda _: f"name: {cls.replace('/', '-')}\nclass: {cls}\nid: \"{iid}\"", t, count=1, flags=re.M)
    skill_md.write_text(t, encoding="utf-8")


def runtime_tools():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import linkfs, catalog
    return linkfs, catalog


def _download(name: str, entry: dict, dest: Path) -> Path:
    """Fetch the skill into DEST (a staging folder, never the installed copy), fix its name or class, write its provenance."""
    if dest.exists():
        shutil.rmtree(dest)
    tar, top = fetch_repo(entry["repo"])
    extract_subdir(tar, top, entry["path"], dest)
    if not (dest / "SKILL.md").exists():
        shutil.rmtree(dest)
        sys.exit(f"{entry['repo']}/{entry['path']} has no SKILL.md")
    cls = entry.get("class")
    fix_class(dest / "SKILL.md", cls, _implementation_id(name, entry)) if cls else fix_name(dest / "SKILL.md", name)
    prov = {"repo": entry["repo"], "path": entry["path"], "group": entry.get("group", "specific"), "fetched": date.today().isoformat(), **({"class": cls} if cls else {})}
    (dest / ".aix-source").write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
    return dest


def _implementation_id(name: str, entry: dict) -> str:
    return f"@{entry['repo'].split('/')[0]}/{name}"


def _link(name: str, entry: dict, dest: Path):
    """A classed skill becomes the chosen implementation of its class; a bare one is linked into every runtime."""
    inst, sk = runtime_tools()
    cls = entry.get("class")
    where = f"{entry['repo']}/{entry['path']} -> .aix/skills/extern/{name}"
    if cls:
        flat, iid = cls.replace("/", "-"), _implementation_id(name, entry)
        sk.set_use(flat, iid)   # aix.py re-applies the installation once the command returns
        print(f"  {name}: {where}; now the implementation of {flat} (id {iid}; back with `aix skills use {flat} default`)")
        return
    for t in inst.TARGETS:
        inst.link_or_copy(dest, ROOT / t / name, copy=False)
    print(f"  {name}: {where} (linked into all runtimes)")


def _security_check(name: str, staged: Path, force: bool):
    """Scan the staged download for the dangerous shapes (skillsec.py) before it replaces anything; refuse it unless
    --force. A refusal leaves the installed copy, if any, exactly as it was."""
    import skillsec
    findings = skillsec.scan_dir(staged, lambda p: f"{name}/{p.relative_to(staged)}")
    if not findings:
        return
    print(f"  {name}: {len(findings)} skill-security finding(s) in the download:")
    for _row, cwe, title, file, ln, snippet, _advice, _acc in sorted(findings, key=lambda x: (x[3], x[4]))[:10]:
        print(f"    {file}:{ln}  {title} ({cwe})")
    if force:
        print(f"  {name}: kept anyway (--force)")
        return
    sys.exit(f"  {name}: not installed, the installed copy (if any) is untouched; review the findings, or re-run with --force to keep it")


def install_one(name: str, entry: dict, force: bool = False):
    """Download into a staging folder outside the project, scan it, then swap it in under .aix/skills/extern/<name>:
    nothing unscanned ever sits where an agent reads skills, and a refused download changes nothing."""
    staging = Path(tempfile.mkdtemp(prefix=f"aix-skill-{name}-"))
    try:
        staged = _download(name, entry, staging / name)
        _security_check(name, staged, force)
        dest = EXTERN / name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(staged), str(dest))
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    _link(name, entry, dest)


# ---- always-on wiring -------------------------------------------------------------------------------------

def always_on_names(text: str):
    sec = text.split(ALWAYS_HEADER, 1)
    return re.findall(r"^- `([^`]+)`", sec[1].split("\n## ", 1)[0], re.M) if len(sec) > 1 else []


def set_always(text: str, names, intro: str):
    """The `## Always-on skills` section rewritten with `names` (removed when empty); the rest of the file untouched."""
    import sections
    block = "" if not names else ALWAYS_HEADER + "\n" + intro + "\n" + "".join(f"- `{n}`\n" for n in names) + "\n"
    return sections.replace_section(text, ALWAYS_HEADER, block)


def mark_always(name: str, on: bool):
    for f, intro in ALWAYS_FILES.items():
        if not f.exists():
            continue
        t = f.read_text(encoding="utf-8")
        names = always_on_names(t)
        names = sorted(set(names) | {name}) if on else [n for n in names if n != name]
        f.write_text(set_always(t, names, intro), encoding="utf-8")


# ---- commands ---------------------------------------------------------------------------------------------

def cmd_registry(group=None, only=None):
    reg = registry()
    for n, e in reg.items():
        if (group and e.get("group", "specific") != group) or (only and n != only):
            continue
        state = "installed" if (EXTERN / n).exists() else "available"
        print(f"{n:32s} {e.get('group', 'specific'):9s} {e['kind']:7s} {state:10s} {e['repo']}  [{e['license']}]" + (f"  class {e['class']}" if e.get("class") else ""))
        print(f"    {e['description']}\n    evidence: {e['evidence']}")
        if e.get("also"):
            print(f"    same repo, add with: aix skills add {n} --extra " + ",".join(e["also"]))
    print(f"\n{len(reg)} known skills. Edit .aix/skills/extern/registry.json to add more (require evidence). "
          "An entry with `class` is installed as that kit class's implementation (selected on add); one without keeps its bare name.")


def _install_extras(name: str, entry: dict, extra):
    for x in extra:
        if x not in entry.get("also", []):
            sys.exit(f"'{x}' is not a listed extra of {name}")
        install_one(x, {"repo": entry["repo"], "path": entry["path"].rsplit("/", 1)[0] + "/" + x, "group": "specific"})


def _make_always(name: str, entry: dict, styles_on: list):
    if entry["kind"] == "style" and any(s != name for s in styles_on):
        print(f"  warning: another style skill is already always-on ({', '.join(styles_on)}); two output styles conflict")
    mark_always(name, True)
    print(f"  {name}: always-on (AGENTS.md, .github/copilot-instructions.md, .cursor/rules/aix.mdc, GEMINI.md)")


def cmd_add(names, always: bool, on_demand: bool, extra, force: bool = False):
    """General skills become always-on unless --on-demand; specific ones stay on-demand unless --always."""
    reg = registry()
    styles_on = [n for n in always_on_names(AGENTS.read_text(encoding="utf-8")) if reg.get(n, {}).get("kind") == "style"]
    for name in names:
        entry = reg.get(name) or sys.exit(f"'{name}' is not in the registry; see `aix skills registry`")
        install_one(name, entry, force)
        _install_extras(name, entry, extra)
        if always or (entry.get("group") == "general" and not on_demand):
            _make_always(name, entry, styles_on)
        if entry.get("after_add"):
            _say_last(f"\n{name}: {entry['after_add']}")


def _say_last(text: str):
    """Printed when the command ends, after the long list of links the installation prints once `add` returns:
    what the person must still do themselves is the last thing on the screen."""
    atexit.register(print, text)


def cmd_remove(names):
    _, sk = runtime_tools()
    for name in names:
        dest = EXTERN / name
        if not dest.exists():
            sys.exit(f"{name} is not installed under .aix/skills/extern/")
        src = _source(json.loads((dest / ".aix-source").read_text(encoding="utf-8"))) if (dest / ".aix-source").exists() else {}
        if src.get("class"):
            flat = src["class"].replace("/", "-")
            shutil.rmtree(dest)
            sk.set_use(flat, None)   # aix.py re-applies the installation once the command returns
            print(f"  removed {name}; {flat} is back to layer precedence")
            continue
        sk.unlink_everywhere(name)
        shutil.rmtree(dest)
        mark_always(name, False)
        print(f"  removed {name}")


def cmd_update(names, force: bool = False):
    """Re-download the named skills (all installed ones by default); the download is scanned like `add`, and one
    with a finding is refused, the installed copy kept, unless --force."""
    targets = names or [p.name for p in EXTERN.iterdir() if (p / ".aix-source").exists()]
    for name in targets:
        if not (EXTERN / name / ".aix-source").exists():
            sys.exit(f"{name} is not installed under .aix/skills/extern/")
        src = _source(json.loads((EXTERN / name / ".aix-source").read_text(encoding="utf-8")))
        install_one(name, {k: src[k] for k in ("repo", "path", "group", "class") if k in src}, force)


USAGE = "usage: aix skills registry | add NAME... [--always|--on-demand] [--extra a,b] [--force] | remove NAME... | update [NAME...] [--force]"


def main(args):
    sub, rest = (args[0], list(args[1:])) if args else ("registry", [])
    always, on_demand, force, extra = "--always" in rest, "--on-demand" in rest, "--force" in rest, []
    if "--extra" in rest:
        i = rest.index("--extra")
        extra = rest[i + 1].split(",")
        del rest[i:i + 2]
    rest = [r for r in rest if r not in ("--always", "--on-demand", "--force")]
    actions = {
        "registry": lambda: cmd_registry(),
        "add": lambda: cmd_add(rest, always, on_demand, extra, force),
        "remove": lambda: cmd_remove(rest),
        "update": lambda: cmd_update(rest, force),
    }
    if sub not in actions or (sub in ("add", "remove") and not rest):
        sys.exit(USAGE)
    actions[sub]()
    return sub != "registry"   # a change: aix.py re-applies the installation


if __name__ == "__main__":
    main(sys.argv[1:])
