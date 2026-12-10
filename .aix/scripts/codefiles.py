"""Leaf: which files are code. The configured code roots (`aix code find`, paths.code_roots), the source
extensions the `aix code` tools understand, and the walk that yields source files below a root."""
import re, sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GENERATED_DIRS = {"node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".git", "target", ".next", "obj"}   # dependencies, build output, git: no tool reads them
SKIP = GENERATED_DIRS | {".aix", "docs", "vendor", "vendors", "third_party", "third-party"}   # nor the code tools: the kit, the docs, other people's code
MINIFIED = (".min.js", ".min.css", ".bundle.js", "-min.js")   # never the project's code
GENERATED = (".g.cs", ".g.i.cs", ".designer.cs", ".generated.cs")   # written by the .NET build or a designer, case aside
LIBRARY = re.compile(r"^(?:jquery|jquery-ui|jquery\.[\w-]+|ace|three|angular|react|react-dom|vue|lodash|underscore|backbone|d3|moment|bootstrap|raphael|morris"
                     r"|highlight|prism|codemirror|html5shiv|respond|modernizr|dat\.gui|mathjax|tinymce|ckeditor)(?:[.-]\d[\w.-]*|[.-]custom[\w.-]*)?\.(?:js|css)$", re.I)
# a vendored library dropped into the tree (static/js/libs/ace.js, jquery-1.10.2.min.js): not the project's code either


def is_vendored(f: Path) -> bool:
    return f.name.endswith(MINIFIED) or f.name.lower().endswith(GENERATED) or bool(LIBRARY.match(f.name))


def code_roots():
    """Where the code tools look by default: the `paths.code_roots` of .aix/config.yaml that exist in this project;
    when none does (code at the root, or in a package named after the project) the whole project, hidden and
    SKIP folders excepted."""
    if (ROOT / "AIX-DEVELOPMENT.md").exists():
        return [".aix/scripts", "tests"]  # the kit itself: its code is the tools, skipped as `.aix` in every project
    roots = ["backend", "frontend", "shared", "infra", "src", "app", "tests", "lib"]
    cfg = ROOT / ".aix" / "config.yaml"
    if cfg.exists():
        m = re.search(r"^\s+code_roots:\s*\[(.*?)\]", cfg.read_text(encoding="utf-8"), re.M)
        if m:
            roots = [x.strip() for x in m.group(1).split(",") if x.strip()]
    found = [r for r in roots if (ROOT / r).exists()]
    return outermost(found) or ["."]


def outermost(roots: list) -> list:
    """Roots with those inside another root dropped: `.` with `src` and `tests` is `.` alone, else every file
    under `src/` would be measured twice (and every function would be its own clone)."""
    def inside(r: str, other: str) -> bool:
        return r != other and (other == "." or (ROOT / r).resolve().is_relative_to((ROOT / other).resolve()))
    return [r for r in roots if not any(inside(r, o) for o in roots)]


CODE_ROOTS = code_roots()


def default_roots():
    """CODE_ROOTS for a tool run without paths, saying so once when it falls back to the whole project."""
    if CODE_ROOTS == ["."]:
        print("code_roots: none of the configured folders exists here; scanning the whole project (`aix code find` sets them)", file=sys.stderr)
    return CODE_ROOTS
EXT = {".py": "python", ".js": "js", ".jsx": "js", ".ts": "js", ".tsx": "js", ".mjs": "js", ".rs": "rust", ".java": "java", ".abap": "abap", ".cs": "csharp"}


def suffixes(lang: str) -> tuple:
    """The extensions of one language in EXT, the only table of them."""
    return tuple(s for s, l in EXT.items() if l == lang)


STYLE_EXT = EXT   # the languages `aix code style` and `stats` read: all of them since C# has its graph (2.23.18)
HUB_FAN = 3


# ---- file discovery -------------------------------------------------------------------------------------

def _is_source(f: Path, base: Path, ext: dict = EXT) -> bool:
    """A non-empty source file whose path below `base` crosses no skipped or hidden folder."""
    inner = f.relative_to(base).parts[:-1] if base.is_dir() else ()
    return f.is_file() and f.suffix in ext and not is_vendored(f) and not any(s in SKIP or s.startswith(".") for s in inner) and f.stat().st_size > 0


def source_files(roots, ext: dict = EXT):
    """The source files below the roots; `ext` says which suffixes count (STYLE_EXT adds the style-only languages)."""
    for root in roots:
        base = (ROOT / root) if not Path(root).is_absolute() else Path(root)
        if not base.exists():
            continue
        for f in ([base] if base.is_file() else sorted(base.rglob("*"))):  # in one order on every system; SKIP applies below the given base only: an explicit `.aix/scripts` target is measured
            if _is_source(f, base, ext):
                yield f  # empty files (bare __init__.py) are not nodes


def files_of(paths, lang: str) -> list:
    """The source files of one language below the paths (each a folder or a file, relative to ROOT or absolute)."""
    return [f for f in source_files(paths) if EXT.get(f.suffix) == lang]


def rel(p: Path) -> str:
    """The path from the project root, with `/` on every system: it names a node, and the configuration, the
    isolations and every report write and compare paths that way."""
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def csharp_test(p: Path) -> bool:
    """.NET names the test project, not a folder: `Shop.Tests/`, `Ordering.UnitTests/`, `OrderServiceTests.cs`."""
    return p.suffix in (".cs", ".cshtml", ".razor") and (p.stem.endswith(("Tests", "Test")) or any(part.endswith(("Tests", "Test")) for part in p.parts[:-1]))
