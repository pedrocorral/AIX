#!/usr/bin/env python3
"""`aix skills` commands. Data lives in catalog.py (leaf); third-party operations in extern.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import (ROOT, SKILLS, catalogue, always_on, disabled, set_disabled, set_use, installed_in, unlink_everywhere)
import linkfs
from guard import checked


def level(flat, info, always):
    return "always" if flat in always else "orchestrator" if info["orchestrator"] else "on-demand"


def state_of(flat, always, off, cat=None):
    if flat in off:
        return "disabled"
    if flat in always:
        return "always"
    return "manual" if cat and cat.get(flat, {}).get("manual") else "on-demand"


@checked
def available_from_registry(cat):
    """Registry skills not yet downloaded, so they show up in the list with state `available`."""
    import json
    reg = SKILLS / "extern" / "registry.json"
    if not reg.exists():
        return {}
    entries = json.loads(reg.read_text(encoding="utf-8"))
    return {n: {"category": "extern", "group": e.get("group", "specific"), "description": e["description"],
                "available": "recommended" if e.get("recommended") else "available"}
            for n, e in entries.items() if not n.startswith("_") and n not in cat}


def installed(flat: str, cat=None) -> dict:
    """The catalogue entry of an installed skill. Otherwise the command stops and says why: a skill of the registry
    not added yet names the command that adds it; any other name is unknown. Every command on one skill asks here."""
    cat = catalogue() if cat is None else cat
    if flat in cat:
        return cat[flat]
    if flat in available_from_registry(cat):
        sys.exit(f"{flat} is a third-party skill that is not installed yet: `aix skills add {flat}` or `aix skills enable {flat}` downloads it "
                 f"(`aix skills info {flat}` shows its source and evidence)")
    sys.exit(f"unknown skill '{flat}' (see `aix skills list`)")


def _skill_line(flat: str, info: dict, state: str, room: int) -> str:
    line = f"{flat:42s} {state:11s} "
    if state == "always":  # marker starts two columns early, overwriting the end of the name if needed
        line = f"{line[:39]}{'(*) always':16s}"
    return line + (info["description"][:room] if room > 20 else "")


def _wanted(cat: dict, order: list, group, category) -> list:
    return [f for f in order if (not group or cat[f]["group"] == group) and (not category or cat[f]["category"] == category)]


def _list_footer(shown: int, cat: dict) -> str:
    overrides = [c for c, i in cat.items() if i.get("layer") not in (None, "kit")]
    text = (f"\n{shown} of {len(cat)} skills. (*) always = applied in every session; manual = only when you invoke it; recommended / available = known, "
            "not downloaded (aix skills add NAME). Details: aix skills info NAME")
    if overrides:
        text += f"\n{len(overrides)} from custom layers: " + ", ".join(f"{c} ({cat[c]['layer']})" for c in overrides)
    return text


def cmd_list(group=None, category=None):
    import shutil
    cat, always, off = catalogue(), always_on(), disabled()
    avail = available_from_registry(cat)
    order = sorted(avail, key=lambda n: avail[n]["available"] != "recommended") + list(cat)  # recommended, available, rest
    cat = dict(cat, **avail)
    head = f"{'SKILL':42s} {'STATE':11s} "
    room = shutil.get_terminal_size((100, 20)).columns - len(head)
    print(head + ("DESCRIPTION" if room > 20 else ""))
    shown = _wanted(cat, order, group, category)
    for flat in shown:
        print(_skill_line(flat, cat[flat], cat[flat].get("available") or state_of(flat, always, off, cat), room))
    print(_list_footer(len(shown), cat))


def _layer_note(info: dict) -> str:
    if info["layer"] == "kit":
        return ""
    return " (override)" if info["shadowed"] else " (new class)"


def cmd_info(flat):
    cat, always, off = catalogue(), always_on(), disabled()
    if flat not in cat and flat in available_from_registry(cat):
        import extern
        return extern.cmd_registry(only=flat)
    info = installed(flat, cat)
    import layers
    src = info["path"] / ".aix-source"
    shown = info["path"].relative_to(ROOT) if info["path"].is_relative_to(ROOT) else info["path"]
    version = f"@{info['version']}" if info.get("version") else ""
    print(f"{flat}\n  state:       {state_of(flat, always, off, cat)}\n  group:       {info['group']}"
          f"\n  level:       {level(flat, info, always)}\n  category:    {info['category']}"
          f"\n  installed:   {', '.join(installed_in(flat)) or '-'}\n  path:        {shown}"
          f"\n  layer:       {info['layer']}{_layer_note(info)}; chosen by {info['chosen_by']}"
          f"\n  id:          {info.get('id') or flat}{version}\n  hash:        {layers.content_hash(info['path'])[:16]}")
    for layer, path, iid in info.get("shadowed", []):
        print(f"  also:        {iid} ({layer} layer) at {path}  -> aix skills use {flat} {iid}")
    if src.exists():
        print(f"  source:      {src.read_text(encoding='utf-8').strip()}")
    print(f"  description: {info['description']}")


def cmd_show(flat):
    info = installed(flat)
    print((info["path"] / "SKILL.md").read_text(encoding="utf-8"))


def cmd_disable(flat):
    installed(flat)
    if flat in always_on():
        print(f"warning: AGENTS.md names {flat}; agents will look for it every session")
    set_disabled(disabled() | {flat}); unlink_everywhere(flat)
    print(f"disabled {flat} (unlinked from all runtimes, recorded in .aix/config.yaml)")


def _names_and_options(rest):
    """(names, options) of a command line; --extra takes the value after it."""
    names, opts, i = [], [], 0
    while i < len(rest):
        step = 2 if rest[i] == "--extra" else 1
        (opts if rest[i].startswith("--") else names).extend(rest[i:i + step])
        i += step
    return names, opts


def cmd_enable_all(rest):
    """aix skills enable NAME... [add's options]: an installed skill is linked again; a skill of the registry not added
    yet is added first (downloaded, scanned, linked), exactly as `aix skills add` does. A name that is neither stops
    the command before anything changes."""
    names, opts = _names_and_options(rest)
    cat = catalogue()
    new = [n for n in names if n not in cat and n in available_from_registry(cat)]
    for n in names:
        if n not in new:
            installed(n, cat)
    if new:
        print(f"not installed yet, added from the registry as `aix skills add` does: {', '.join(new)}")
        _extern(None).main(["add", *new, *opts])
    for n in names:
        if n not in new:
            cmd_enable(n)


def cmd_enable(flat):
    path = installed(flat)["path"]
    set_disabled(disabled() - {flat})
    import agents
    for t in agents.skill_dirs(ROOT):
        linkfs.link_or_copy(path, ROOT / t / flat, copy=False)
    print(f"enabled {flat} (linked into all runtimes)")



def cmd_always(flat, on: bool):
    """aix skills always|on-demand NAME: whether AGENTS.md names an installed skill for every session."""
    installed(flat)
    _extern(None).mark_always(flat, on)
    print(f"  {flat}: {'always-on' if on else 'on-demand'}")


def cmd_use(flat, iid):
    """aix skills use CLASS ID | CLASS default: pick the implementation of a class, or return to layer precedence."""
    cat = catalogue()
    installed(flat, cat)
    ids = {cat[flat].get("id") or flat: cat[flat]["layer"]} | {i: l for l, _, i in cat[flat].get("shadowed", [])}
    if iid == "default":
        set_use(flat, None)
    elif iid not in ids:
        sys.exit(f"{flat} has no implementation '{iid}'. Known: " + ", ".join(f"{i} ({l} layer)" for i, l in ids.items()))
    else:
        set_use(flat, iid)   # aix.py re-applies the installation once the command returns
    print(f"{flat}: now " + ("layer precedence" if iid == "default" else iid))
    cmd_info(flat)


GROUPS = ("general", "specific")


def split_filters(rest):
    """Pull group (general|specific) and category words out of a filter list."""
    group = next((r for r in rest if r in GROUPS), None)
    category = next((r for r in rest if r not in GROUPS), None)
    return group, category


def _extern(_args):
    import extern
    return extern


def _skill_dir(name: str):
    """The folder of an installed skill: by its flat name as the catalogue has it (core-sdd-workflow, ponytail), or by
    its folder name (sdd-workflow); None when neither."""
    entry = catalogue().get(name)
    if entry:
        return entry["path"]
    for f in SKILLS.rglob("SKILL.md"):
        if f.parent.name == name:
            return f.parent
    return None


def cmd_security(rest: list):
    """Scan every installed skill and the project's instruction files (or the named skills) for the dangerous
    shapes of skillsec.py; `--gate` exits 1 on a finding."""
    import skillsec
    from codefiles import rel
    gate = "--gate" in rest
    names = [r for r in rest if not r.startswith("--")]
    if names:
        findings = []
        for name in names:
            d = _skill_dir(name) or sys.exit(f"'{name}' is not an installed skill")
            findings += skillsec.scan_dir(d, rel)
    else:
        findings = skillsec.scan_tree(ROOT, rel)
    _print_security(findings)
    if gate and findings:
        sys.exit(1)


def _print_security(findings: list):
    print("SKILL SECURITY: the skills and instruction files an agent reads")
    for _row, cwe, title, file, ln, snippet, advice, _acc in sorted(findings, key=lambda x: (x[3], x[4])):
        print(f"  {file}:{ln}  {title} ({cwe})")
        print(f"      {snippet}")
        print(f"      -> {advice}")
    print(f"  findings to review {len(findings)}" + ("" if findings else "; the skills and instruction files are clean"))


SKILLS_USAGE = "usage: aix skills [list|general|specific [category] | info NAME | show NAME | enable NAME... [add's options] | disable NAME... | registry | add NAME [--always] [--force] | remove NAME | update [--force] | always|on-demand NAME | security [NAME...] [--gate]]"
EXTERN_COMMANDS = ("add", "remove", "update")
NEEDS_NAME = ("show", "info", "disable", "enable", "always", "on-demand")
CHANGES = ("use", "enable", "disable", "always", "on-demand", *EXTERN_COMMANDS)   # aix.py re-applies the installation


def _valid(sub: str, rest: list) -> bool:
    if sub in NEEDS_NAME:
        return bool(rest)
    return len(rest) == 2 if sub == "use" else True


def _actions(args, rest: list) -> dict:
    """Sub-command -> what to run, for the parsed rest of the line."""
    return {
        "list": lambda: cmd_list(*split_filters(rest)),
        "show": lambda: cmd_show(rest[0]),
        "info": lambda: cmd_info(rest[0]),
        "use": lambda: cmd_use(rest[0], rest[1]),
        "disable": lambda: [cmd_disable(f) for f in rest],
        "enable": lambda: cmd_enable_all(rest),
        "always": lambda: [cmd_always(f, True) for f in rest],
        "on-demand": lambda: [cmd_always(f, False) for f in rest],
        "registry": lambda: _extern(args).cmd_registry(split_filters(rest)[0]),
        "security": lambda: cmd_security(rest),
        **{name: (lambda: _extern(args).main(args)) for name in EXTERN_COMMANDS},
    }


def main(args):
    """aix skills [SUB ...]: a bare group or category name lists it."""
    sub, rest = (args[0], list(args[1:])) if args else ("list", [])
    categories = {d.name for d in SKILLS.iterdir() if d.is_dir()}
    if (sub in GROUPS or sub in categories) and sub != "security":   # `security` is the scanner; list that category with `aix skills list security`
        sub, rest = "list", [sub] + rest
    actions = _actions(args, rest)
    if sub not in actions or not _valid(sub, rest):
        sys.exit(SKILLS_USAGE)
    actions[sub]()
    return sub in CHANGES


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main(sys.argv[1:])
