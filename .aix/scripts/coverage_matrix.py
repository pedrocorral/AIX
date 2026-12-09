#!/usr/bin/env python3
"""Generate docs/tests/coverage-matrix.md: requirement -> test specs -> code markers.
Reads IDs from docs front-matter and grep-scans code roots for @implements / @tests / @mitigates markers.
This is the ONLY sanctioned 'whole project' scan; it is cheap (regex, no LLM) and produces a small table."""
import re
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from codefiles import CODE_ROOTS, SKIP  # the configured code roots (paths.code_roots, `aix code find`), one list for every tool
MARK = re.compile(r"@(implements|tests|mitigates)\s+([A-Z]+-[A-Z0-9]+(?:-\d{3,4})?(?:\s*,\s*[A-Z]+-[A-Z0-9]+(?:-\d{3,4})?)*)")


def fm_ids(folder, prefix):
    out = {}
    for md in (ROOT / folder).rglob("*.md"):
        t = md.read_text(encoding="utf-8", errors="replace")
        m = re.search(rf"^id:\s*({prefix}-[A-Z0-9-]+)", t, re.M)
        if m:
            cov = re.search(r"^covers:\s*\[?([^\]\n]*)", t, re.M)
            out[m.group(1)] = (md.relative_to(ROOT), [c.strip() for c in cov.group(1).split(",")] if cov else [])
    return out


def fm_status(folder, prefix):
    """id -> front-matter status for every doc with that ID prefix."""
    out = {}
    for md in (ROOT / folder).rglob("*.md"):
        t = md.read_text(encoding="utf-8", errors="replace")
        m = re.search(rf"^id:\s*({prefix}-[A-Z0-9-]+)", t, re.M)
        s = re.search(r"^status:\s*([a-z-]+)", t, re.M)
        if m and s:
            out[m.group(1)] = s.group(1)
    return out


CLAIMS = (  # (folder, prefix, statuses that need a marker, marker word)
    ("docs/requirements", "FR", ("implemented", "verified"), "implements"), ("docs/requirements", "NFR", ("implemented", "verified"), "implements"),
    ("docs/requirements", "API", ("implemented", "verified"), "implements"), ("docs/tests", "TS", ("automated",), "tests"),
    ("docs/security", "VUL", ("mitigated",), "mitigates"),
)


def status_drift():
    """Docs that claim more than the code shows. Errors: a status nobody can reach without a marker.
    FR/NFR/API `implemented`|`verified` need @implements; TS `automated` needs @tests; VUL `mitigated` needs @mitigates."""
    code = scan_code()
    errs = []
    for folder, prefix, needing, marker in CLAIMS:
        for rid, st in fm_status(folder, prefix).items():
            if st in needing and rid not in code:
                errs.append(f"{rid} is `{st}` but no {'test' if marker == 'tests' else 'code'} carries `@{marker} {rid}`")
    return errs


SKIP_SUFFIXES = {".png", ".jpg", ".lock", ".min.js"}


def _markers_in(f: Path):
    try:
        text = f.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return
    for m in MARK.finditer(text):
        yield from re.split(r"\s*,\s*", m.group(2))


def _code_files():
    for root in CODE_ROOTS:
        base = ROOT / root
        for f in (base.rglob("*") if base.exists() else []):
            if f.is_file() and not any(s in f.parts for s in SKIP) and f.suffix not in SKIP_SUFFIXES:
                yield f


def scan_code():
    hits = defaultdict(set)
    for f in _code_files():
        for rid in _markers_in(f):
            hits[rid].add(f.relative_to(ROOT).as_posix())
    return hits


if __name__ == "__main__":
    reqs = {**fm_ids("docs/requirements", "FR"), **fm_ids("docs/requirements", "NFR"), **fm_ids("docs/requirements", "API")}
    tests = fm_ids("docs/tests", "TS")
    vuls = fm_ids("docs/security", "VUL")
    code = scan_code()
    by_req = defaultdict(list)
    for tid, (_, covers) in tests.items():
        for r in covers:
            by_req[r].append(tid)
    lines = ["# Coverage matrix (generated — do not edit)", "",
             "| Requirement | Test specs | Implemented in | Tested in | Gap |", "|---|---|---|---|---|"]
    for rid in sorted(reqs):
        ts = by_req.get(rid, [])
        impl = sorted(code.get(rid, []))
        tested = sorted({f for t in ts for f in code.get(t, [])})
        gap = []
        if not ts: gap.append("no test spec")
        if not impl: gap.append("no code")
        if ts and not tested: gap.append("spec not automated")
        lines.append(f"| {rid} | {', '.join(ts) or '—'} | {', '.join(impl) or '—'} | {', '.join(tested) or '—'} | {', '.join(gap) or 'ok'} |")
    orphans = [t for t, (_, c) in tests.items() if not c or all(r not in reqs for r in c)]
    if orphans:
        lines += ["", "## Orphan test specs (no valid requirement)", *[f"- {t}" for t in sorted(orphans)]]
    mit = [f"- {v}: {', '.join(sorted(code[v]))}" for v in sorted(vuls) if v in code]
    lines += ["", "## Vulnerability mitigations found in code", *(mit or ["- none"])]
    out = ROOT / "docs" / "tests" / "coverage-matrix.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)} ({len(reqs)} requirements, {len(tests)} test specs)")
