"""C# call-graph benchmark: the calls `aix code graph --functions` resolves in C# without a compiler, against the
calls Roslyn's semantic model binds (tests/benchmark/csharp/Calls.cs, built as for csharpstyle.py; the projects are
compiled as for csharpgraph.py).

Per folder: how many of the compiler's caller -> callee pairs the kit has, by how the call is made (a method, a
local function, an extension method, a constructor, a property, a method named and not called, an operator, a
member without a body whose implementations are the targets, an override that may run in place of the method bound) and, for methods, by how the receiver is written;
how many of the kit's pairs the compiler does not have; a sample of both. Both sides are compared between the
kit's nodes (overloads share one). Not part of the test suite.
Usage: python3 tests/benchmark/csharpcallgraph.py [--bench DIR] FOLDER [FOLDER ...]"""
import collections, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / ".aix" / "scripts"))
import csharpcalls, csharpedges, csharpgraph, csharpstyle  # noqa: E402
from codefiles import source_files  # noqa: E402

KINDS = ("method", "local", "extension", "constructor", "property", "group", "operator", "interface", "override")
RECEIVERS = ("bare", "self", "type", "Name", "name", "expression")
SAMPLE = 12


def kit_nodes(files: list) -> dict:
    """{(file, line of the unit's name): node} as the kit names its units."""
    out = {}
    for fx in csharpcalls._files([str(f) for f in files]):
        for unit in fx.units:
            out[str(fx.f), fx.shaped.count("\n", 0, unit["name_pos"]) + 1] = fx.node(unit)
    return out


def roslyn_calls(bench: Path, files: list, node: dict) -> tuple:
    """({(from, to): {(kind, receiver)}} between the kit's nodes, how many of the compiler's calls touch a unit the kit does not list)."""
    rows = csharpstyle.referee_rows(bench, csharpgraph._listing(csharpedges.Index(files)), "--calls")
    found, unknown = collections.defaultdict(set), 0
    for r in rows:
        for c in r["calls"]:
            a, b = node.get((r["file"], c["From"])), node.get((c["File"], c["To"]))
            unknown += a is None or b is None
            if a and b and a != b:
                found[a, b].add((c["Kind"], c["Receiver"]))
    return found, unknown


def _first(how: set, order: tuple, at: int) -> str:
    return next(k for k in order if k in {h[at] for h in how})


def _rate(has: int, total: int) -> str:
    return f"Roslyn {total:>6}  kit has {has:>6}  ({100 * has / max(total, 1):.1f} %)"


def _table(title: str, order: tuple, pairs: dict, ours: set) -> list:
    """One line per class of the compiler's pairs: how many, and how many the kit has."""
    total, has = collections.Counter(pairs.values()), collections.Counter(cls for pair, cls in pairs.items() if pair in ours)
    return [f"  {title}"] + [f"    {cls:<12} {_rate(has[cls], total[cls])}" for cls in order if total[cls]]


def _samples(folder: Path, kind: dict, ours: set, extra: list) -> list:
    """The first pairs the kit misses, by kind, and the first only the kit has."""
    short = lambda pair: "  ->  ".join(os.path.relpath(p, folder) for p in pair)
    listed = lambda title, pairs: f"  {title}: {len(pairs)}" + "".join(f"\n    {short(p)}" for p in pairs[:SAMPLE])
    missed = {cls: sorted(pair for pair in kind if pair not in ours and kind[pair] == cls) for cls in KINDS if cls in kind.values()}
    return [listed(f"missed, {cls}", pairs) for cls, pairs in missed.items()] + [listed("kit only", extra)]


def report(folder: Path, theirs: dict, ours: set, unknown: int) -> tuple:
    """Prints one folder; (the compiler's pairs, the ones the kit has, the kit's pairs) for the total."""
    kind = {pair: _first(how, KINDS, 0) for pair, how in theirs.items()}
    receiver = {pair: _first(how, RECEIVERS, 1) for pair, how in theirs.items() if kind[pair] == "method"}
    extra = sorted(ours - theirs.keys())
    print(f"{folder.name}: {_rate(len(ours & theirs.keys()), len(theirs))}; kit {len(ours)} pairs, {len(extra)} only the kit has "
          f"({100 * len(extra) / max(len(ours), 1):.1f} %); {unknown} compiler calls on a unit the kit does not list")
    print("\n".join(_table("by kind", KINDS, kind, ours) + _table("methods by receiver", RECEIVERS, receiver, ours) + _samples(folder, kind, ours, extra)))
    return len(theirs), len(ours & theirs.keys()), len(ours)


def main(argv: list) -> int:
    bench = Path(os.environ.get("BENCH_DIR", Path.home() / ".cache" / "aix" / "bench"))
    if argv[:1] == ["--bench"]:
        bench, argv = Path(argv[1]), argv[2:]
    if not argv:
        sys.exit(__doc__.split("Usage: ")[1])
    counts = []
    for folder in (Path(a).resolve() for a in argv):
        files = sorted(f for f in source_files([str(folder)]) if f.suffix == ".cs")
        theirs, unknown = roslyn_calls(bench, files, kit_nodes(files))
        counts.append(report(folder, theirs, csharpcalls.function_graph([str(folder)])[1], unknown))
    roslyn, both, kit = (sum(c[i] for c in counts) for i in range(3))
    print(f"total: {_rate(both, roslyn)}; kit {kit} pairs, {kit - both} only the kit has ({100 * (kit - both) / max(kit, 1):.1f} %)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
