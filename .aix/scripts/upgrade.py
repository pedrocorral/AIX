#!/usr/bin/env python3
"""aix upgrade — bring a project's copy of the kit up to this kit checkout, without touching the project's own work.

What may change is decided by payload.py, the same list `aix install` copies (nothing else is ever touched):
  owned   overwritten, removed if gone from the kit (scripts, bin, templates, meta-docs, instructions, profiles,
          skill categories, skills/INDEX.md, skills/extern/registry.json, policies, CLAUDE.md)
  merged  AGENTS.md, GEMINI.md (kit text + project's "## Always-on skills" and "## Project notes" sections)
          .aix/config.yaml (kit text + project's disabled_skills, instructions, profile, use, source, paths.code_roots lines and style: block)
  seeded  docs/ (never touched)
  layer   .aix/org/, .aix/custom/: refreshed when the origin (or --from-org / --from-custom SRC) has the folder, else left;
          org/ is overridden (--merge-org merges), custom/ merged (--override-custom replaces it whole); see source.py
  Unlisted, therefore never touched: .aix/skills/extern downloads, runtime folders, code.
  1.x layout  a root framework.yaml: kit-owned folders are moved under .aix/ first (migrate_layout)
Runs from the KIT's scripts (not the project's), so it always carries the newest logic."""
import filecmp, re, shutil, subprocess, sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import payload
from answer import ask
from project import same_folder
MERGED_FILES = payload.merged_paths(KIT)
PROJECT_KEYS = payload.PROJECT_KEYS  # config.yaml lines the project owns
OLD_LAYOUT = {"scripts": ".aix/scripts", "templates": ".aix/templates", "skills": ".aix/skills", "docs/meta-docs": ".aix/meta-docs",
              "framework.yaml": ".aix/config.yaml"}
OLD_TEXT = [("docs/meta-docs/", ".aix/meta-docs/"), ("`skills/INDEX.md`", "`.aix/skills/INDEX.md`"), ("`skills/`", "`.aix/skills/`"),
            ("| `meta-docs/` |", "| `../.aix/meta-docs/` |"), ("`meta-docs/INDEX.md`", "`.aix/meta-docs/INDEX.md`"),
            ("`meta-docs/conventions/", "`.aix/meta-docs/conventions/"), ("framework.yaml", ".aix/config.yaml")]
KEEP_SECTIONS = ("## Always-on skills", "## Project notes")


def version_of(root: Path) -> str:
    m = re.search(r"^version:\s*([^\s#]+)", (root / ".aix" / "config.yaml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "?"


def _payload_files(base: Path) -> set:
    return {p.relative_to(base) for p in base.rglob("*") if p.is_file() and payload.is_payload_file(p.relative_to(base))} if base.exists() else set()


def diff_dir(src: Path, dst: Path):
    """Return (added, updated, removed) file lists comparing kit dir `src` with project dir `dst`."""
    src_files, dst_files = _payload_files(src), _payload_files(dst)
    added = sorted(src_files - dst_files)
    updated = [rel for rel in sorted(src_files & dst_files) if not filecmp.cmp(src / rel, dst / rel, shallow=False)]
    removed = sorted(dst_files - src_files)
    return added, updated, removed


def _owned_rows(project: Path, d: str) -> list:
    src, dst = KIT / d, project / d
    if src.is_dir():
        a, u, r = diff_dir(src, dst)
        return [(d, "add", x) for x in a] + [(d, "update", x) for x in u] + [(d, "remove", x) for x in r]
    if src.exists() and (not dst.exists() or not filecmp.cmp(src, dst, shallow=False)):
        return [(".", "update" if dst.exists() else "add", Path(d))]
    return []


def plan(project: Path):
    """Everything the upgrade would do, as (label, action, path) rows."""
    sys.path.insert(0, str(KIT / ".aix" / "scripts"))
    import agents as agmod
    chosen = agmod.selected(project)
    rows = [row for d in payload.owned_paths(KIT, chosen) for row in _owned_rows(project, d)]
    for f in payload.merged_paths(KIT, chosen):
        current = (project / f).read_text(encoding="utf-8") if (project / f).exists() else None
        if merged_text(project, f) != current:
            rows.append((".", "merge" if current is not None else "add", Path(f)))
    return rows


def section(text: str, header: str) -> str:
    """The section starting at `header` up to the next H2 (or end), or ''."""
    if header not in text:
        return ""
    rest = text.split(header, 1)[1]
    body = rest.split("\n## ", 1)[0]
    return header + body.rstrip("\n") + "\n\n"


def _kit_text(project: Path, name: str) -> str:
    """The kit's text of a merged file: pointer files come from the layer-resolved template."""
    if name in ("CLAUDE.md", "GEMINI.md"):
        import seed
        agent = payload.AGENT_OF[name]
        return seed.pointer_text(project, name, seed.POINTERS[agent][1])
    return (KIT / name).read_text(encoding="utf-8")


def _merge_sections(kit_text: str, proj_text: str) -> str:
    """AGENTS.md / GEMINI.md / CLAUDE.md: the kit's text plus the project's managed sections."""
    out = kit_text
    for h in KEEP_SECTIONS:
        keep = section(proj_text, h)
        if keep and h not in out:
            out = out.rstrip("\n") + "\n\n" + keep
    return out


def _carry_key(out: str, proj_text: str, key: str) -> str:
    """Copy one project-owned key (and, for maps such as use: and style:, its indented body) into the kit's text."""
    pat = rf"^{key}:.*\n(?:[ \t]+\S.*\n?)*"
    m = re.search(pat, proj_text, re.M)
    if not m:
        return out
    block = m.group(0) if m.group(0).endswith("\n") else m.group(0) + "\n"
    if re.search(rf"^{key}:", out, re.M):
        return re.sub(pat, lambda _: block, out, count=1, flags=re.M)
    return out.rstrip("\n") + "\n" + block


def _merge_config(kit_text: str, proj_text: str) -> str:
    """config.yaml: the kit's clean text, then the project's own keys and its code_roots line win."""
    out = payload.clean_config(kit_text)
    proj_text = proj_text.replace("aix/stacks/", "aix/frameworks/")  # 2.8.3 renamed the kit's framework standards
    for key in PROJECT_KEYS:
        out = _carry_key(out, proj_text, key)
    m = re.search(r"^[ \t]+code_roots:.*$", proj_text, re.M)  # nested under paths:, set by `aix code find`
    if m:
        out = re.sub(r"^[ \t]+code_roots:.*$", lambda _: m.group(0), out, count=1, flags=re.M)
    return out


def _merge(name: str, kit_text: str, proj_text: str) -> str:
    """Pointer files merge by section; everything else by config keys."""
    if name in ("AGENTS.md", "GEMINI.md", "CLAUDE.md"):
        return _merge_sections(kit_text, proj_text)
    return _merge_config(kit_text, proj_text)


def merged_text(project: Path, name) -> str:
    name = str(name)
    proj_text = (project / name).read_text(encoding="utf-8") if (project / name).exists() else ""
    return _merge(name, _kit_text(project, name), proj_text)


def apply(project: Path, rows):
    for d, action, rel in rows:
        src, dst = KIT / d / rel, project / d / rel
        if action == "remove":
            dst.unlink()
            parent = dst.parent
            while parent != project and not any(parent.iterdir()):
                parent.rmdir(); parent = parent.parent
        elif action == "merge" or (d == "." and str(rel) in MERGED_FILES):
            dst.write_text(merged_text(project, rel), encoding="utf-8")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            copy_content(src, dst)


def copy_content(src: Path, dst: Path):
    """Copy bytes and the executable bit only. Never copy ownership or timestamps: the project's files may belong
    to another user (shared checkout, /tmp copy) and utime/chown would fail there."""
    import os, stat
    shutil.copyfile(src, dst)
    if os.access(src, os.X_OK):
        try:
            os.chmod(dst, os.stat(dst).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass   # a filesystem without modes (some mounts): the copy is still complete


def line_count(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0


def line_delta(src: Path, dst: Path, new_text: str = None) -> str:
    """'+a -r lines' from the project's file to what the upgrade would write (the kit file, or `new_text`)."""
    import difflib
    a = dst.read_text(encoding="utf-8", errors="replace").splitlines() if dst.exists() else []
    b = new_text.splitlines() if new_text is not None else src.read_text(encoding="utf-8", errors="replace").splitlines()
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return f"+{added} -{removed} lines"


def _merge_note(rel: Path, dst: Path) -> str:
    if rel.name == "config.yaml":
        return ", keeping your disabled_skills, instructions, profile, use, source and style limits"
    kept = [h for h in KEEP_SECTIONS if section(dst.read_text(encoding="utf-8"), h)] if dst.exists() else []
    return ", keeping your " + " and ".join(f"'{h[3:]}'" for h in kept) if kept else ""


def describe(project: Path, d: str, action: str, rel: Path, edited=()) -> str:
    """One verbose line for the dry run: what happens to this file and how big the change is."""
    src, dst = KIT / d / rel, project / d / rel
    shown = f"{d}/{rel}" if d != "." else str(rel)
    warn = "  !! LOCAL EDIT WILL BE LOST (move the change to the kit)" if shown in edited else ""
    if action == "add":
        return f"  add     {shown}  ({line_count(src)} lines, new in kit)"
    if action == "remove":
        return f"  remove  {shown}  ({line_count(dst)} lines, no longer in kit)"
    if action == "merge":
        return f"  merge   {shown}  (kit text{_merge_note(rel, dst)}; {line_delta(src, dst, merged_text(project, rel))})"
    return f"  update  {shown}  ({line_delta(src, dst)}){warn}"


def confirm(question: str) -> bool:
    if not sys.stdin.isatty():
        sys.exit("no terminal to confirm; rerun with --yes")
    return ask(question).lower() in ("y", "yes")


def old_layout(project: Path) -> bool:
    return (project / "framework.yaml").exists() and not (project / ".aix" / "config.yaml").exists()


ROOT_LAUNCHERS = ("aix", "aix.cmd")
POINTER_TEXT_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md", ".cursor/rules/aix.mdc", "docs/INDEX.md")


def _rewrite_old_paths(project: Path):
    for f in POINTER_TEXT_FILES:
        p = project / f
        if p.exists():
            text = p.read_text(encoding="utf-8")
            for a, b in OLD_TEXT:
                text = text.replace(a, b)
            p.write_text(text, encoding="utf-8")


def migrate_layout(project: Path, dry: bool):
    """1.x layout -> 2.0: kit-owned folders move under .aix/, root launchers go, pointer texts are rewritten.
    Project-owned docs, code, runtime folders and git history are untouched (moves are plain renames)."""
    moves = [(project / src, project / dst) for src, dst in OLD_LAYOUT.items() if (project / src).exists()]
    launchers = [f for f in ROOT_LAUNCHERS if (project / f).exists()]
    print("  1.x layout detected: migrating to .aix/ (kit-owned folders move; only the root launchers are deleted)")
    for src, dst in moves:
        print(f"    move    {src.relative_to(project)} -> {dst.relative_to(project)}")
    for f in launchers:
        print(f"    remove  {f}  (the aix on PATH runs .aix/scripts/aix.py)")
    if dry:
        return
    (project / ".aix").mkdir(exist_ok=True)
    for src, dst in moves:
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
    for f in launchers:
        (project / f).unlink()
    _rewrite_old_paths(project)


def _layer_flags(args) -> dict:
    """--from-org SRC / --from-custom SRC taken out of args (in place)."""
    out = {}
    for layer in ("org", "custom"):
        flag = f"--from-{layer}"
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args) or args[i + 1].startswith("-"):
                sys.exit(f"aix upgrade {flag} SOURCE needs a source")
            out[layer] = args[i + 1]; del args[i:i + 2]
    return out


def _find_target(args) -> Path:
    from project import find_project
    project = Path(args[0]).resolve() if args else find_project(Path.cwd())
    if project is None or not ((project / ".aix" / "config.yaml").exists() or (project / "framework.yaml").exists()):
        sys.exit("aix upgrade: no project found (nearest .aix/config.yaml, or a 1.x framework.yaml); pass the project path")
    return project


def _layer_modes(args) -> dict:
    """--merge-org / --override-custom taken out of args (in place): the refresh mode against the layer's default."""
    out = {}
    for flag, layer, mode in (("--merge-org", "org", "merge"), ("--override-custom", "custom", "override")):
        if flag in args:
            out[layer] = mode; args.remove(flag)
    return out


def _refresh_layers(project: Path, layer_src: dict, dry: bool, modes: dict = None):
    """Follow the recorded origin (a fork may replace the kit) and refresh org/ and custom/."""
    global KIT
    import source as srcmod
    src = srcmod.configured(project)
    origin = KIT
    if src:
        kind, payload_root, _bare = srcmod.classify(srcmod.fetch(src, refresh=not dry))
        if kind == "kit":
            KIT = origin = payload_root
        else:
            layer_src["org"] = layer_src.get("org") or src
        print(f"  origin: {src} ({kind})")
    srcmod.install_layers(project, srcmod.resolve_layers(origin, srcmod.layer_sources(project, layer_src), refresh=not dry), dry=dry, modes=modes)
    if not dry:
        import lessons
        lessons.ensure(project)  # an override without the source's lessons leaves none: the empty notes come back


def _migrate_if_old(project: Path, yes: bool, dry: bool) -> bool:
    """Returns True when the run should stop here (dry run of a migration)."""
    if not old_layout(project):
        return False
    if not dry and not yes and not confirm("  Migrate this project's kit files into .aix/ (2.0 layout)? [y/N] "):
        sys.exit("aborted")
    migrate_layout(project, dry)
    if dry:
        print("  (after the migration, the plan below would apply)")
    return dry


def _print_rows(project: Path, rows, edited):
    for area in dict.fromkeys(d for d, _, _ in rows):
        print(f"  [{area if area != '.' else 'root'}]")
        for d, action, rel in rows:
            if d == area:
                print("  " + describe(project, d, action, rel, edited))


def _print_plan(project: Path, rows, edited, dry: bool):
    counts = {a: sum(1 for _, x, _ in rows if x == a) for a in ("add", "update", "remove", "merge")}
    print("  plan: " + ", ".join(f"{n} {a}" for a, n in counts.items() if n) + (" (dry run, nothing written)" if dry else ""))
    _print_rows(project, rows, edited)
    if edited:
        print(f"  !! {len(edited)} kit-owned file(s) were edited in this project; upgrade overwrites them (see lines above)")
    print("  untouched: docs/ (requirements, tests, security, conflicts, operations, road-map), .aix/skills/extern, your config values, runtime folders, your code")


RENAMED_DOC_IDS = {"CONFLICT-RULES": "CONFLICTS-RULES", "DM-FIELD-DICTIONARY": "DATA-FIELD-DICTIONARY"}   # 2.21.41: guide docs seeded under a scheme prefix


def migrate_doc_ids(project: Path):
    """Two kit-seeded guide docs carried ids in the CONFLICT and DM namespaces, which `aix docs validate` now reads
    as malformed ids (2.21.41): their `id:` is renamed in place, nothing else in the file changes."""
    for rel, (old, new) in {"docs/conflicts/rules.md": ("CONFLICT-RULES", "CONFLICTS-RULES"), "docs/requirements/data-model/field-dictionary.md": ("DM-FIELD-DICTIONARY", "DATA-FIELD-DICTIONARY")}.items():
        f = project / rel
        if f.is_file() and f"id: {old}\n" in f.read_text(encoding="utf-8", errors="replace"):
            f.write_text(f.read_text(encoding="utf-8", errors="replace").replace(f"id: {old}\n", f"id: {new}\n", 1), encoding="utf-8")
            print(f"  docs: id {old} -> {new} in {rel} (a guide, not an id of the scheme)")


def _apply_plan(project: Path, rows, yes: bool):
    import manifest, gitignore
    print("\n  WARNING: `aix upgrade` is an experimental feature. Kit-owned files listed above are overwritten;\n"
          "  your git history is the backup. Review the plan before answering.")
    if not yes and not confirm("  Are you sure you want to use this? [y/N] "):
        sys.exit("aborted")
    apply(project, rows)
    migrate_doc_ids(project)
    manifest.write_manifest(project)
    gitignore.ask_and_apply(project, yes=yes, label="aix upgrade")  # after the files, so the agents line is final
    print(f"  applied {len(rows)} changes; relinking skills in the project")
    if subprocess.call([sys.executable, str(project / ".aix" / "scripts" / "aix.py"), "install"], cwd=project, stdout=subprocess.DEVNULL):
        sys.exit("aix upgrade: the files are upgraded, but relinking the skills failed (the reason is above); run `aix install` in the project")
    print("  done. Run `aix doctor` and `aix docs validate` in the project.")


def main(args):
    yes, dry = "--yes" in args, "--dry-run" in args
    args = [a for a in args if a not in ("--yes", "--dry-run")]
    layer_src, modes = _layer_flags(args), _layer_modes(args)
    project = _find_target(args)
    _refresh_layers(project, layer_src, dry, modes)
    if _migrate_if_old(project, yes, dry):
        return
    if same_folder(project, KIT):
        sys.exit("aix upgrade: you are running this project's own copy of aix, which cannot upgrade itself. "
                 "Run the kit checkout's aix (the one on PATH, or /path/to/kit/aix upgrade) from inside the project.")
    rows = plan(project)
    print(f"upgrade {project}\n  kit {version_of(KIT)} (this checkout: {KIT})  ->  project {version_of(project)}")
    if not rows:
        print("  already up to date")
        if not dry:
            import gitignore
            gitignore.ask_and_apply(project, yes=yes, label="aix upgrade")
        return
    import manifest
    _print_plan(project, rows, set(manifest.modified_kit_files(project) or []), dry)
    if dry:
        print("  then: relink skills in the project (aix install) and suggest aix doctor + aix docs validate")
        return
    _apply_plan(project, rows, yes)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main(sys.argv[1:])
