"""C# units benchmark: what `aix code style` reads in C# files without a parser, against Roslyn, the compiler's parser.

The referee is tests/benchmark/csharp (a console program on the Roslyn of the .NET SDK, nothing to restore), built
once into BENCH_DIR/csharp-units by BENCH_DIR/dotnet/dotnet. Per file both sides list the units (methods,
constructors, operators, accessors, local functions, expression-bodied members) by the line of their name, with the
parameters, the path count (the kit's cyclomatic: 1 + if, loops, case labels, switch arms, catch, &&, ||, and, or, ??, ?:) and the deepest
block. Printed: the totals, then every unit one side has and the other has not, and every number that differs,
with file:line for reading by hand. Of an `#if` both read the first branch (the referee rewrites the conditions).
A file Roslyn reports syntax errors in is counted apart (a template with placeholders). Not part of the test suite.

With --sonar the referee is SonarAnalyzer.CSharp (BENCH_DIR/sonar-csharp/pkg/analyzers, the NuGet package unpacked):
its cognitive (S3776) and cyclomatic (S1541) complexity per unit, both thresholds at their lowest, against the
kit's. Printed per metric: how many units get the same number, how the others differ, who is over the kit's limit
on either side, and the largest differences with file:line.
Usage: python3 tests/benchmark/csharpstyle.py [--bench DIR] [--sonar] FOLDER [FOLDER ...]"""
import collections, json, os, subprocess, sys, tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT / ".aix" / "scripts"))
import stylemetrics  # noqa: E402
from codefiles import STYLE_EXT, source_files  # noqa: E402

REFEREE = Path(__file__).resolve().parent / "csharp" / "Units.csproj"
SONAR = (("cognitive", "S3776", 0, 15), ("cyclomatic", "S1541", 1, 10))   # (the kit's key, Sonar's rule, what an unreported unit has, the kit's limit)
NUMBERS = (("parameters", "params"), ("cyclomatic", "cyclomatic"), ("nesting", "nesting"))   # (Roslyn's key, the kit's key)


def dotnet(bench: Path) -> list:
    exe = bench / "dotnet" / "dotnet"
    if not exe.exists():
        sys.exit(f"no .NET SDK at {exe}: install it with dotnet-install.sh --install-dir {bench / 'dotnet'}")
    return [str(exe)]


def referee(bench: Path) -> list:
    """The command that runs the Roslyn program, built on first use outside the repository."""
    out = bench / "csharp-units"
    dll = out / "bin" / "Units.dll"
    if not dll.exists() or dll.stat().st_mtime < max(f.stat().st_mtime for f in REFEREE.parent.glob("*.cs*")):
        env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
        subprocess.run(dotnet(bench) + ["build", str(REFEREE), "-c", "Release", "-o", str(out / "bin"), f"-p:BaseIntermediateOutputPath={out / 'obj'}/"],
                       check=True, capture_output=True, env=env)
    return dotnet(bench) + [str(dll)]


def referee_rows(bench: Path, files: list, *mode) -> list:
    """The JSON lines the referee prints for the files, one run for all of them."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as listing:
        listing.write("\n".join(str(f) for f in files))
    try:
        out = subprocess.run(referee(bench) + [*mode, "@" + listing.name], check=True, capture_output=True, text=True).stdout
    finally:
        os.unlink(listing.name)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def roslyn_units(bench: Path, files: list) -> dict:
    """{file: (why it is left apart or "", {line: unit})} from the referee."""
    rows = referee_rows(bench, files)
    return {r["file"]: ("syntax errors" if r["error"] else "", {u["line"]: u for u in r["units"]}) for r in rows}


def kit_units(f: Path) -> dict:
    return {fx["line"]: fx for fx in stylemetrics.functions_in(f)}


def compare(f: Path, theirs: dict, ours: dict) -> list:
    """The differences of one file: (kind, file:line, text)."""
    out = [("missed", f"{f}:{line}", f"{u['name']} ({u['kind']})") for line, u in sorted(theirs.items()) if line not in ours]
    out += [("invented", f"{f}:{line}", fx["name"]) for line, fx in sorted(ours.items()) if line not in theirs]
    for line in sorted(set(theirs) & set(ours)):
        for key, mine in NUMBERS:
            if theirs[line][key] != ours[line][mine]:
                out.append((mine, f"{f}:{line}", f"{ours[line]['name']}: Roslyn {theirs[line][key]}, kit {ours[line][mine]}"))
    return out


def tally(files: list, roslyn: dict) -> tuple:
    """(totals, differences, {why: files left apart}) over the files both sides can read."""
    totals, differences, apart = dict(files=0, roslyn=0, kit=0, same=0), [], {}
    for f in files:
        why, theirs = roslyn.get(str(f), ("", {}))
        if why:
            apart[why] = apart.get(why, 0) + 1
            continue
        ours = kit_units(f)
        found = compare(f, theirs, ours)
        differences += found
        differ = {where for kind, where, _ in found if kind not in ("missed", "invented")}
        for key, more in (("files", 1), ("roslyn", len(theirs)), ("kit", len(ours)), ("same", len(set(theirs) & set(ours)) - len(differ))):
            totals[key] += more
    return totals, differences, apart


def report(files: list, roslyn: dict) -> int:
    totals, differences, apart = tally(files, roslyn)
    left = ", ".join(f"{n} with {why}" for why, n in sorted(apart.items())) or "none"
    print(f"{totals['files']} files (left apart: {left}): Roslyn {totals['roslyn']} units, kit {totals['kit']}, identical {totals['same']}")
    for kind in ("missed", "invented", "params", "cyclomatic", "nesting"):
        rows = [d for d in differences if d[0] == kind]
        print(f"\n{kind}: {len(rows)}")
        print("\n".join(f"  {where}  {text}" for _, where, text in rows[:60]))
    return 1 if differences else 0


def sonar_values(bench: Path, files: list) -> dict:
    """{(file, line, rule): value} as SonarAnalyzer reports them."""
    analyzer = bench / "sonar-csharp" / "pkg" / "analyzers" / "SonarAnalyzer.CSharp.dll"
    if not analyzer.exists():
        sys.exit(f"no SonarAnalyzer at {analyzer}: unpack the SonarAnalyzer.CSharp NuGet package into {analyzer.parents[2]}/pkg")
    return {(r["file"], r["line"], r["rule"]): r["value"] for r in referee_rows(bench, files, "--sonar", str(analyzer))}


def sonar_report(files: list, sonar: dict) -> int:
    units = [(f, fx) for f in files for fx in stylemetrics.functions_in(f)]
    print(f"{len(files)} files, {len(units)} units")
    for key, rule, silent, limit in SONAR:
        pairs = [(fx[key], sonar.get((str(f), fx["line"], rule), silent), f"{f}:{fx['line']}  {fx['name']}") for f, fx in units]
        print(f"\n{key} ({rule}): " + _metric_lines(pairs, limit))
    return 0


EDGE = {-4: "<=", 4: ">="}   # the spread ends at four either way


def _metric_lines(pairs: list, limit: int) -> str:
    """How one metric compares: (ours, theirs, where) per unit."""
    spread = collections.Counter(max(-4, min(4, ours - theirs)) for ours, theirs, _ in pairs)
    over = collections.Counter((ours > limit, theirs > limit) for ours, theirs, _ in pairs)
    worst = sorted((p for p in pairs if p[0] != p[1]), key=lambda p: -abs(p[0] - p[1]))[:25]
    return "\n".join([f"same {spread[0]} of {len(pairs)} ({100 * spread[0] / max(len(pairs), 1):.1f} %)",
                      "  kit minus Sonar: " + "  ".join(f"{EDGE.get(d, '')}{d:+d}: {spread[d]}" for d in range(-4, 5) if d and spread[d]),
                      f"  over {limit}: both {over[True, True]}, kit only {over[True, False]}, Sonar only {over[False, True]}"]
                     + [f"    kit {ours:>3}  Sonar {theirs:>3}  {where}" for ours, theirs, where in worst])


def main(argv: list) -> int:
    bench = Path(os.environ.get("BENCH_DIR", Path.home() / ".cache" / "aix" / "bench"))
    if argv[:1] == ["--bench"]:
        bench, argv = Path(argv[1]), argv[2:]
    sonar = argv[:1] == ["--sonar"]
    argv = argv[1:] if sonar else argv
    if not argv:
        sys.exit(__doc__)
    files = sorted(f for f in source_files([str(Path(a).resolve()) for a in argv], STYLE_EXT) if f.suffix == ".cs")
    return sonar_report(files, sonar_values(bench, files)) if sonar else report(files, roslyn_units(bench, files))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
