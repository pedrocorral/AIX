#!/usr/bin/env python3
"""Leaf: detect the language runtimes a project targets, and where that is declared.

Python   pyproject.toml requires-python | .python-version | <venv>/pyvenv.cfg | python3 on PATH (assumed)
JS/TS    tsconfig.json compilerOptions.target (ES year) | package.json engines.node
Rust     Cargo.toml rust-version | edition
Java     pom.xml maven.compiler.release/source | build.gradle(.kts) languageVersion / sourceCompatibility
C#       Directory.Build.props or *.csproj LangVersion | TargetFramework(s) (the language version that target defaults to)
Returns {lang: (version_tuple_or_None, human_label, source)}; unknown versions are reported, never guessed."""
import json, os, re, shutil, subprocess
from pathlib import Path
from codefiles import GENERATED_DIRS
from guard import checked


def _min_version(spec: str):
    """'>=3.10,<4' -> (3, 10); '^3.11' / '~=3.9' / '3.12.*' -> the lower bound."""
    m = re.search(r"(?:>=|\^|~=|==|~)?\s*(\d+)\.(\d+)", spec)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _first(root: Path, names, depth=2):
    for d in [root, *[p for p in root.rglob("*") if p.is_dir() and len(p.relative_to(root).parts) <= depth and not GENERATED_DIRS & set(p.parts)]]:
        for n in names:
            if (d / n).is_file():
                yield d / n


def _python_from_declaration(root: Path):
    """pyproject requires-python, then .python-version."""
    for f in _first(root, ["pyproject.toml"]):
        m = re.search(r'requires-python\s*=\s*"([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))
        if m and _min_version(m.group(1)):
            return _min_version(m.group(1)), f"Python {m.group(1)}", f"{f.relative_to(root).as_posix()} requires-python"
    for f in _first(root, [".python-version"]):
        v = _min_version(f.read_text(encoding="utf-8").strip())
        if v:
            return v, f"Python {v[0]}.{v[1]}", f.relative_to(root).as_posix()
    return None


def _python_from_venv(root: Path):
    candidates = [root / d / "pyvenv.cfg" for d in (".venv", "venv")]
    candidates += [c for sub in root.iterdir() if sub.is_dir() and not sub.name.startswith(".") for c in (sub / ".venv" / "pyvenv.cfg", sub / "venv" / "pyvenv.cfg")]
    for f in [v for v in candidates if v.is_file()]:
        m = re.search(r"^version(?:_info)?\s*=\s*(\d+)\.(\d+)", f.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            return (int(m.group(1)), int(m.group(2))), f"Python {m.group(1)}.{m.group(2)}", f"{f.relative_to(root).as_posix()} (venv)"
    return None


def working_python():
    """(command, version) of the first of python3 / python on PATH that runs, or None. On Windows `python3` may be the
    Microsoft Store shortcut, which is on PATH and runs nothing."""
    for name in ("python3", "python"):
        exe = shutil.which(name)
        try:
            v = _min_version(subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10).stdout) if exe else None
        except (OSError, subprocess.SubprocessError):
            v = None
        if v:
            return name, v
    return None


def _python_on_path():
    found = working_python()
    if not found:
        return None
    v = found[1]
    return (v, f"Python {v[0]}.{v[1]}", "python on PATH (assumed: nothing in the project declares a version)") if v else None


def python(root: Path):
    return _python_from_declaration(root) or _python_from_venv(root) or _python_on_path() or (None, "Python: version unknown", "nothing declares it")


ES_TARGETS = {"es3": 3, "es5": 5, "es6": 2015, "es2015": 2015, "es2016": 2016, "es2017": 2017, "es2018": 2018, "es2019": 2019,
              "es2020": 2020, "es2021": 2021, "es2022": 2022, "es2023": 2023, "es2024": 2024, "esnext": 2024}


def _node_year(major: int) -> int:
    return 2022 if major >= 18 else 2020 if major >= 14 else 2018 if major >= 10 else 2015


@checked
def _engines(pkg: dict):
    return pkg.get("engines", {}).get("node")


def _engines_node(f: Path):
    try:
        return _engines(json.loads(f.read_text(encoding="utf-8", errors="replace")))
    except (json.JSONDecodeError, TypeError, AttributeError):
        return None


def javascript(root: Path):
    for f in _first(root, ["tsconfig.json", "tsconfig.base.json"]):
        m = re.search(r'"target"\s*:\s*"([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))
        if m and m.group(1).lower() in ES_TARGETS:
            return (ES_TARGETS[m.group(1).lower()],), f"TypeScript, target {m.group(1)}", f"{f.relative_to(root).as_posix()} compilerOptions.target"
    for f in _first(root, ["package.json"]):
        node = _engines_node(f)
        if node and _min_version(node):
            year = _node_year(_min_version(node)[0])
            return (year,), f"Node {node} (≈ ES{year})", f"{f.relative_to(root).as_posix()} engines.node"
    return None, "JavaScript: target unknown", "no tsconfig target or engines.node"


def rust(root: Path):
    for f in _first(root, ["Cargo.toml"]):
        text = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'rust-version\s*=\s*"(\d+)\.(\d+)', text)
        if m:
            return (int(m.group(1)), int(m.group(2))), f"Rust {m.group(1)}.{m.group(2)}", f"{f.relative_to(root).as_posix()} rust-version"
        m = re.search(r'edition\s*=\s*"(\d{4})"', text)
        if m:
            floor = {"2015": (1, 0), "2018": (1, 31), "2021": (1, 56), "2024": (1, 85)}.get(m.group(1), (1, 0))
            return floor, f"Rust edition {m.group(1)} (≥ {floor[0]}.{floor[1]})", f"{f.relative_to(root).as_posix()} edition"
    return None, "Rust: version unknown", "no Cargo.toml"


def java(root: Path):
    for f in _first(root, ["pom.xml"]):
        m = re.search(r"<(?:maven\.compiler\.(?:release|source)|java\.version|release)>\s*(?:1\.)?(\d+)", f.read_text(encoding="utf-8", errors="replace"))
        if m:
            return (int(m.group(1)),), f"Java {m.group(1)}", f"{f.relative_to(root).as_posix()}"
    for f in _first(root, ["build.gradle", "build.gradle.kts"]):
        m = re.search(r"(?:languageVersion\s*=?\s*JavaLanguageVersion\.of\(|sourceCompatibility\s*=?\s*(?:JavaVersion\.VERSION_)?['\"]?(?:1\.)?)(\d+)", f.read_text(encoding="utf-8", errors="replace"))
        if m:
            return (int(m.group(1)),), f"Java {m.group(1)}", f"{f.relative_to(root).as_posix()}"
    return None, "Java: version unknown", "no pom.xml / build.gradle"


CSHARP_BY_TARGET = {5: 9, 6: 10, 7: 11, 8: 12, 9: 13, 10: 14}   # .NET 5 and later: one C# version per target
PROJECT_FILES = ("Directory.Build.props", "*.csproj")


def _csharp_of_target(tfm: str):
    """The C# version a target framework compiles by default: `net8.0` -> (12,), `netstandard2.1` and
    `netcoreapp3.1` -> (8,), .NET Framework and `netstandard2.0` -> (7, 3); None for a name not known here."""
    m = re.match(r"net(\d+)\.\d", tfm)
    if m:
        return (CSHARP_BY_TARGET[int(m.group(1))],) if int(m.group(1)) in CSHARP_BY_TARGET else None
    if re.match(r"netstandard2\.1|netcoreapp3", tfm):
        return (8,)
    return (7, 3) if re.match(r"net(?:standard|coreapp|4\d)", tfm) else None


def _csharp_in(f: Path, root: Path):
    """What one project file declares: an explicit LangVersion wins over the lowest of its target frameworks."""
    text = f.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"<LangVersion>\s*(\d+)(?:\.(\d+))?", text)
    if m:
        version = (int(m.group(1)),) + ((int(m.group(2)),) if m.group(2) and m.group(2) != "0" else ())
        return version, f"C# {'.'.join(map(str, version))}", f"{f.relative_to(root).as_posix()} LangVersion"
    m = re.search(r"<TargetFrameworks?>([^<]+)<", text)
    known = sorted((v, t) for v, t in ((_csharp_of_target(t.strip()), t.strip()) for t in (m.group(1).split(";") if m else [])) if v)
    if not known:
        return None
    version, target = known[0]
    return version, f"C# {'.'.join(map(str, version))} ({target})", f"{f.relative_to(root).as_posix()} TargetFramework"


def _folders(root: Path, depth: int = 3):
    """The folders down to `depth` below the root, build and dependency folders never entered."""
    for here, dirs, _files in os.walk(root):
        yield Path(here)
        deep = len(Path(here).relative_to(root).parts) >= depth
        dirs[:] = [] if deep else sorted(d for d in dirs if not d.startswith(".") and d not in GENERATED_DIRS | {"bin"})   # bin/: .NET build output


def csharp(root: Path):
    folders = list(_folders(root))
    for pattern in PROJECT_FILES:
        for f in (f for d in folders for f in sorted(d.glob(pattern))):
            found = _csharp_in(f, root)
            if found:
                return found
    return None, "C#: version unknown", "no LangVersion or TargetFramework in a .csproj"


DETECTORS = {"python": python, "js": javascript, "rust": rust, "java": java, "csharp": csharp}   # the languages with a runtime to read
LANGS = tuple(DETECTORS)


def detect(root: Path, langs=LANGS):
    return {lang: DETECTORS[lang](root) for lang in langs}


if __name__ == "__main__":
    import sys
    for lang, (v, label, src) in detect(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()).items():
        print(f"{lang:7s} {label:40s} {src}")
