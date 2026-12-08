"""C# security benchmark: what `aix code security` and the C# taint paths report in C# files, against the security
rules and hotspots of SonarAnalyzer.CSharp (tests/benchmark/csharp/Security.cs, built as for csharpstyle.py).

Per folder: for each Sonar rule the kit has a rule for, how many of Sonar's findings the kit has at the same file
within NEAR lines, and the kit's findings of those weaknesses Sonar does not have; the Sonar rules the kit has no
rule for are counted apart. Sonar compiles against the shared frameworks only, so its rules that need a type of
a NuGet package stay silent, and its taint engine is not in the open analyzer: the kit's taint paths have no
referee here. Not part of the test suite.
Usage: python3 tests/benchmark/csharpsecurity.py [--bench DIR] FOLDER [FOLDER ...]"""
import collections, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / ".aix" / "scripts"))
import codesecurity, csharpstyle, csharptaint  # noqa: E402
from codefiles import source_files  # noqa: E402

CWE = {"S2077": "CWE-89", "S2245": "CWE-338", "S4790": "CWE-328", "S5542": "CWE-327", "S5547": "CWE-327", "S2092": "CWE-614",
       "S3330": "CWE-614", "S5122": "CWE-942", "S4502": "CWE-352", "S4830": "CWE-295", "S5773": "CWE-502", "S2755": "CWE-611",
       "S2068": "CWE-798", "S6418": "CWE-798", "S6781": "CWE-798", "S5659": "CWE-347"}
# no kit rule: S5332 (any `http://` literal), S4036 (a command found through PATH), S6444 (a regex without a timeout)
NEAR = 3      # lines between where Sonar and the kit put the same finding (a statement over several lines)
SAMPLE = 12


def sonar_findings(bench: Path, files: list) -> list:
    analyzer = bench / "sonar-csharp" / "pkg" / "analyzers" / "SonarAnalyzer.CSharp.dll"
    if not analyzer.exists():
        sys.exit(f"no SonarAnalyzer.CSharp at {analyzer}: unpack the NuGet package there")
    return [(r["rule"], r["file"], r["line"]) for r in csharpstyle.referee_rows(bench, files, "--security", str(analyzer))]


def kit_findings(folder: Path) -> list:
    """(CWE, file, line, title) of the kit's rule and taint findings in the C# files of the folder."""
    found = codesecurity.scan([str(folder)]) + csharptaint.taint([str(folder)])
    return [(fx[1], fx[3], fx[4], fx[2]) for fx in found if str(fx[3]).endswith(".cs")]


def _near(finding: tuple, others: list) -> bool:
    cwe, file, line = finding
    return any(c == cwe and f == file and abs(l - line) <= NEAR for c, f, l in others)


def _rule_lines(sonar: list, ours: list) -> list:
    """Per Sonar rule: its findings, and how many the kit has when it has a rule for the weakness."""
    by_rule = collections.defaultdict(list)
    for rule, f, line in sonar:
        by_rule[rule].append((CWE.get(rule), f, line))
    has = {rule: sum(1 for fx in found if _near(fx, ours)) if rule in CWE else "-" for rule, found in by_rule.items()}
    return [f"  {rule} {CWE.get(rule, 'no kit rule'):<12} Sonar {len(found):>4}  kit has {has[rule]:>4}" for rule, found in sorted(by_rule.items())]


def _sample(title: str, rows: list, folder: Path) -> str:
    return f"  {title}: {len(rows)}" + "".join(f"\n    {r[0]}  {os.path.relpath(r[1], folder)}:{r[2]}" for r in sorted(rows)[:SAMPLE])


def report(folder: Path, sonar: list, kit: list) -> None:
    ours = [fx[:3] for fx in kit]
    theirs = [(CWE[rule], f, line) for rule, f, line in sonar if rule in CWE]
    print(f"{folder.name}: Sonar {len(sonar)} findings ({len(theirs)} of rules the kit has), kit {len(kit)} in C# files")
    print("\n".join(_rule_lines(sonar, ours)))
    print(_sample("Sonar only", [fx for fx in theirs if not _near(fx, ours)], folder))
    print(_sample("kit only (weaknesses Sonar has a rule for)", _kit_only(kit, theirs), folder))
    other = collections.Counter(fx[0] for fx in kit if fx[0] not in CWE.values())
    print("  kit, weaknesses with no Sonar rule here: " + (", ".join(f"{c} {n}" for c, n in sorted(other.items())) or "none"))


def _kit_only(kit: list, theirs: list) -> list:
    return [fx for fx in kit if fx[0] in CWE.values() and not _near(fx[:3], theirs)]


def main(argv: list) -> int:
    bench = Path(os.environ.get("BENCH_DIR", Path.home() / ".cache" / "aix" / "bench"))
    if argv[:1] == ["--bench"]:
        bench, argv = Path(argv[1]), argv[2:]
    if not argv:
        sys.exit(__doc__.split("Usage: ")[1])
    for folder in (Path(a).resolve() for a in argv):
        files = sorted(f for f in source_files([str(folder)]) if f.suffix == ".cs")
        report(folder, sonar_findings(bench, files), kit_findings(folder))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
