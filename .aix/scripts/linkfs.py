"""Leaf: the skill folders the agents read and how a skill gets there. Flat names (`security-audit-injection`),
the leaf skills of a tree, and one link or copy per skill into each selected agent's folder."""
import filecmp, os, shutil
from pathlib import Path

import agents
from fsops import patiently as _patiently, remove_link as _remove_link


TARGETS = [a["skills"] for a in agents.AGENTS.values() if a["skills"]]  # every folder the kit knows; a project links the selected ones


def flat_name(rel_parts):
    """.aix/skills/<cat>/<name> -> cat-name; .aix/skills/extern/<name> -> name (third-party skills keep their own name)."""
    return "-".join(rel_parts[1:]) if rel_parts[0] == "extern" else "-".join(rel_parts)


def leaf_skills(skills_dir: Path):
    for skill_md in sorted(skills_dir.rglob("SKILL.md")):
        rel = skill_md.parent.relative_to(skills_dir)
        yield skill_md.parent, flat_name(rel.parts)


def _side_link(src: Path, dst: Path):
    """A link to src made next to dst under a side name, returned only when it leads to src; else None and nothing left
    at dst. Windows may let a link be made that does not resolve, and deletes a removed link only once no program holds
    it: a try made at dst itself would leave dst half-gone, refusing writes ("Access is denied") for a while."""
    for n, target in enumerate((os.path.relpath(src, dst.parent), str(src.resolve()))):
        side = dst.with_name(f"{dst.name}.aix-link{n}")
        if not _cleared(side):
            continue   # a try of an earlier run is still being deleted: the next name, or a copy
        try:
            os.symlink(target, side, target_is_directory=True)
        except (OSError, NotImplementedError):
            return None
        if side.exists():
            return side
        _cleared(side)
    return None


def _cleared(side: Path) -> bool:
    """No link left at the side name; False when one is there and cannot be removed yet (prune_dangling removes it later)."""
    try:
        if side.is_symlink():   # some systems report a link made and make none
            _remove_link(side)
        return True
    except OSError:
        return False


def _linked(src: Path, dst: Path) -> bool:
    """Make dst a link to src when this system makes links that lead somewhere; dst is touched only then."""
    side = _side_link(src, dst)
    if side is None:
        return False
    os.replace(side, dst)
    return True


def _same_file(a: Path, b: Path) -> bool:
    return b.is_file() and not b.is_symlink() and a.stat().st_size == b.stat().st_size and filecmp.cmp(a, b, shallow=False)


def refresh_copy(src: Path, dst: Path):
    """Make the folder dst hold exactly src's files, writing only what differs. Deleting a folder and creating it again at
    once fails on Windows while another program still holds a file of the old one; nothing here deletes dst itself."""
    wanted = {p.relative_to(src): p.is_dir() for p in src.rglob("*")}
    for p in sorted(dst.rglob("*"), reverse=True):   # deepest first: a folder is empty when its turn comes
        if wanted.get(p.relative_to(dst)) != (p.is_dir() and not p.is_symlink()):
            _patiently(shutil.rmtree if p.is_dir() and not p.is_symlink() else os.unlink, p)
    for rel, is_dir in sorted(wanted.items()):
        if is_dir:
            (dst / rel).mkdir(exist_ok=True)
        elif not _same_file(src / rel, dst / rel):
            _patiently(shutil.copy2, src / rel, dst / rel)


def _replace_by_link(src: Path, dst: Path) -> bool:
    """Swap a copied folder for a link when a link can be made here; the copy stays when it cannot."""
    side = _side_link(src, dst)
    if side is None:
        return False
    _patiently(shutil.rmtree, dst)
    os.replace(side, dst)
    return True


def link_or_copy(src: Path, dst: Path, copy: bool):
    """Put src at dst as a link, or as a copy when asked or when no link can be made; returns what was done. A copy
    made before is brought up to date in place."""
    if not copy and dst.is_symlink() and dst.resolve() == src.resolve():
        return "linked"  # already right: touch nothing (the kit checkout may belong to another user)
    if dst.is_symlink() or dst.is_file():
        _remove_link(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not copy and (_replace_by_link(src, dst) if dst.is_dir() else _linked(src, dst)):
        return "linked"
    _copy_into(src, dst)
    return "copied" if copy else "copied (symlink unavailable)"


def _copy_into(src: Path, dst: Path):
    """A first copy whole; a copy already there brought up to date in place."""
    if dst.is_dir():
        refresh_copy(src, dst)
    else:
        _patiently(shutil.copytree, src, dst)
