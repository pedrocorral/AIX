"""C# dependency benchmark: the file-to-file edges `aix code graph` reads from C# without a compiler, against the
edges Roslyn's semantic model binds (tests/benchmark/csharp/Edges.cs, built as for csharpstyle.py).

Per folder, compiled as one: how many of the compiler's edges the kit has, split by how the compiler found them
(the file names a type, calls an extension method, or only uses a member of a type it never names: the last kind
the kit cannot see by design), how many of the kit's edges the compiler does not have, and a sample of both.
Not part of the test suite.
Usage: python3 tests/benchmark/csharpgraph.py [--bench DIR] FOLDER [FOLDER ...]"""
import collections, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / ".aix" / "scripts"))
import csharpedges, csharpstyle  # noqa: E402
from codefiles import source_files  # noqa: E402

KINDS = ("type", "extension", "member")   # how the compiler found an edge, the first that applies
SAMPLE = 12


def roslyn_edges(bench: Path, idx, node: dict) -> dict:
    """{(from, to): kind} as the compiler binds them, between the nodes of the kit's graph: the first kind that applies.
    The referee compiles project by project, with the references the kit read from the `.csproj` files."""
    rows = csharpstyle.referee_rows(bench, _listing(idx), "--edges")
    found = collections.defaultdict(set)
    for source, e in [(node[r["file"]], e) for r in rows for e in r["edges"] if e["to"] in node]:
        if node[e["to"]] != source:
            found[source, node[e["to"]]] |= set(e["how"])
    return {pair: next(k for k in KINDS if k in how) for pair, how in found.items()}


def _listing(idx) -> list:
    """What the referee reads: each file with its project, each project with what it references."""
    lines = [f"{f}\t{project}" for f, project in idx.project.items()]
    return lines + [f"ref\t{project}\t{other}" for project, others in idx.references.items() for other in sorted(others)]


def kit_edges(files: list, idx, node: dict) -> set:
    pairs = {(node[str(f)], node[str(t)]) for f in files for t in csharpedges.module_edges(f, idx)}
    return {(a, b) for a, b in pairs if a != b}


def report(folder: Path, files: list, nodes: int, theirs: dict, ours: set) -> None:
    short = lambda pair: "  ->  ".join(os.path.relpath(p, folder) for p in pair)
    by_kind = collections.Counter(theirs.values())
    found = collections.Counter(kind for pair, kind in theirs.items() if pair in ours)
    extra = sorted(ours - theirs.keys())
    print(f"{folder.name}: {len(files)} files, {nodes} nodes, Roslyn {len(theirs)} edges, kit {len(ours)}")
    for kind in KINDS:
        print(f"  {kind:<10} Roslyn {by_kind[kind]:>6}  kit has {found[kind]:>6}  ({100 * found[kind] / max(by_kind[kind], 1):.1f} %)")
    print(f"  kit only   {len(extra):>6}  ({100 * len(extra) / max(len(ours), 1):.1f} % of the kit's edges)")
    missed = sorted(pair for pair, kind in theirs.items() if pair not in ours and kind != "member")
    for title, pairs in (("missed (a type or an extension is named)", missed), ("kit only", extra)):
        print(f"  {title}: {len(pairs)}" + "".join(f"\n    {short(p)}" for p in pairs[:SAMPLE]))


def main(argv: list) -> int:
    bench = Path(os.environ.get("BENCH_DIR", Path.home() / ".cache" / "aix" / "bench"))
    if argv[:1] == ["--bench"]:
        bench, argv = Path(argv[1]), argv[2:]
    if not argv:
        sys.exit(__doc__)
    for folder in [Path(a).resolve() for a in argv]:
        files = sorted(f for f in source_files([str(folder)]) if f.suffix == ".cs")
        idx = csharpedges.Index(files)
        node = {str(f): str(csharpedges.node_of(f, idx)) for f in files}
        report(folder, files, len(set(node.values())), roslyn_edges(bench, idx, node), kit_edges(files, idx, node))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
