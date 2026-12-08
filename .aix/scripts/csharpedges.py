"""Leaf over csharplex: what a C# file depends on, without a compiler. C# has no import of a file: a file names a
type, and the namespaces it can see say which type that is. So the index holds every type the project declares
(class, struct, interface, enum, record, delegate; nested ones too) under its namespace, and every extension method
under the namespace of its class; a file's edges go to

  - the files that declare a type it names, when that type's namespace is visible to it: its own namespace and the
    ones around it, its `using` lines, the `global using` lines of its project (the folder of the nearest `.csproj`);
  - the files that declare an extension method it calls (`.AddOrders(`) from a visible namespace;
  - the files that declare a type it writes with its full name (`Shop.Orders.Order`, `using static`, an alias).

A name several projects declare (a `Post` in the tests and one in the benchmarks) is the nearest one: the file's own
project, else a project its `.csproj` references, else all of them. A partial type is declared in several files:
they are one node of the graph, named after the file with the shortest path (`node_of`), and who names the type
depends on that node. An attribute is named without its suffix (`[Fact]` is `FactAttribute`). A type used without
being named (`var order = repo.Next(); order.Total`) is no edge: only the
compiler knows what `order` is. Benchmark section 34 measures this against Roslyn's semantic model."""
import re
from collections import Counter, defaultdict
from pathlib import Path

from csharplex import mask

TYPE = re.compile(r"\b(class|struct|interface|enum|record)\s+(?:(?:struct|class)\s+)?@?(\w+)(?=\s*[<({:;]|\s*$|\s+where\b)", re.M)
DELEGATE = re.compile(r"\bdelegate\s+[\w<>\[\],.?\s]+?\s+@?(\w+)\s*(?:<[^<>()]*>)?\s*\(")
EXTENSION = re.compile(r"\bstatic\s+[^;{}=]*?\b(\w+)\s*(?:<[^<>()]*>)?\s*\(\s*(?:\[[^\]]*\]\s*)?this\s")
NAMESPACE = re.compile(r"\bnamespace\s+([\w.]+)\s*([;{])")
USING = re.compile(r"^[ \t]*(global\s+)?using\s+(?:static\s+)?(?:\w+\s*=\s*)?([\w.]+)[^;\n]*;", re.M)
DECLARATIVE = re.compile(r"^[ \t]*(?:(?:global\s+)?using\s+(?:static\s+)?(?:\w+\s*=\s*)?[\w.]+[^;\n]*;|namespace\s+[\w.]+\s*;?)", re.M)
WORD = re.compile(r"[A-Za-z_]\w*")
CALLED = re.compile(r"\.\s*(\w+)\s*(?:<[^<>()]*>)?\s*\(")
DOTTED = re.compile(r"(?<![\w.])(?:global::)?(\w+(?:\s*\.\s*\w+)+)")
REFERENCE = re.compile(r"<ProjectReference\s+Include=\"([^\"]+)\"")
BODY = re.compile(r"[;{(]")
BRACE, PARENTHESIS = re.compile(r"[{}]"), re.compile(r"[()]")
MODIFIERS = 40   # characters before a type's keyword where `partial` can be
AFTER_DOT = re.compile(r"\.\s*([A-Za-z_]\w*)")
PARTIAL = re.compile(r"\bpartial\s+$")
NOT_A_NAME = {"where", "in", "is", "as", "new", "and", "or", "not"}   # `where T : class where U : struct`


def _closing(code: str, pos: int, pair=None, depth: int = 0) -> int:
    """Where the bracket opened at `pos` is closed, the end of the text when it never is (the masked text has no
    bracket that is not code). `pair` is the pattern of the two brackets, braces unless given; `depth` is 1 when
    `pos` is just past the opening one."""
    for m in (pair or BRACE).finditer(code, pos):
        depth += 1 if m.group(0) in "{(" else -1
        if not depth:
            return m.start()
    return len(code)


def _namespaces(code: str) -> list:
    """(start, end, name) of every namespace: a file-scoped one covers the rest of the file."""
    return [(m.start(), _closing(code, m.end() - 1) if m.group(2) == "{" else len(code), m.group(1)) for m in NAMESPACE.finditer(code)]


def _type_span(code: str, m) -> tuple:
    """(start, end, name) of a type: to the brace that closes its body, or to its `;` when it has none."""
    opener = BODY.search(code, m.end())
    while opener and opener.group(0) == "(":   # a primary constructor or a base call
        opener = BODY.search(code, _closing(code, opener.end(), PARENTHESIS, 1) + 1)
    if not opener:
        return m.start(), len(code), m.group(2)
    return m.start(), _closing(code, opener.start()) if opener.group(0) == "{" else opener.start(), m.group(2)


def _namespace_at(spans: list, pos: int) -> str:
    return ".".join(name for start, end, name in spans if start <= pos < end)


def _around(namespace: str) -> set:
    """A namespace and the ones around it: code in `Shop.Orders.Rules` sees `Shop.Orders`, `Shop` and the global one."""
    parts = namespace.split(".") if namespace else []
    return {".".join(parts[:n]) for n in range(len(parts) + 1)}


def _project_of(f: Path, known: dict) -> Path:
    """The folder of the nearest `.csproj` above a file: its `global using` lines reach that far."""
    for folder in f.resolve().parents:
        if folder not in known:
            known[folder] = sorted(folder.glob("*.csproj"))
        if known[folder]:
            return folder
    return f.resolve().parent


def _referenced(known: dict) -> dict:
    """project folder -> the project folders its `.csproj` files reference, the references of those included."""
    direct = {}
    for folder, projects in [(folder, projects) for folder, projects in known.items() if projects]:
        texts = [p.read_text(encoding="utf-8", errors="replace") for p in projects]
        direct[folder] = {(folder / m.group(1).replace("\\", "/")).resolve().parent for text in texts for m in REFERENCE.finditer(text)}
    reach = {}
    for folder in direct:
        seen, todo = set(), list(direct[folder])
        while todo:
            other = todo.pop()
            if other not in seen:
                seen.add(other)
                todo += direct.get(other, ())
        reach[folder] = seen
    return reach


class Index:
    """What the project's C# files declare: `types` and `extensions` map a name to [(namespace, file)], `full` a
    full name to its files, `shared` a project folder to the namespaces its `global using` lines open."""
    def __init__(self, files):
        self.code, self.types, self.extensions = {}, defaultdict(list), defaultdict(list)
        self.full, self.shared, self.project, self.parts, known = defaultdict(set), defaultdict(set), {}, defaultdict(set), {}
        for f in [f for f in files if f.suffix == ".cs"]:
            code = self.code[f] = mask(f.read_text(encoding="utf-8", errors="replace"))
            self.project[f] = _project_of(f, known)
            self.shared[self.project[f]] |= {m.group(2) for m in USING.finditer(code) if m.group(1)}
            self._declare(f, code, _namespaces(code))
        self.references = _referenced(known)
        self.node = {f: min(group, key=lambda p: (len(str(p)), str(p))) for group in _groups(self.parts.values()) for f in group}

    def _declare(self, f: Path, code: str, spans: list):
        types = [m for m in TYPE.finditer(code) if m.group(2) not in NOT_A_NAME]
        inside = sorted(spans + [_type_span(code, m) for m in types])   # a nested type is declared inside its type, not in the namespace
        for name, pos in [(m.group(2), m.start()) for m in types] + [(m.group(1), m.start()) for m in DELEGATE.finditer(code)]:
            holder = ".".join(n for start, end, n in inside if start < pos < end)
            self._type(f, name, holder, bool(PARTIAL.search(code, max(pos - MODIFIERS, 0), pos)))
        for m in EXTENSION.finditer(code):
            self.extensions[m.group(1)].append((_namespace_at(spans, m.start()), f))

    def _type(self, f: Path, name: str, holder: str, partial: bool):
        self.types[name].append((holder, f))
        self.full[f"{holder}.{name}".lstrip(".")].add(f)
        if partial:
            self.parts[(self.project[f], holder, name)].add(f)

    def visible(self, f: Path) -> set:
        """The namespaces whose types the file may name without qualifying them."""
        code = self.code[f]
        spans = _namespaces(code)
        own = {around for start, _end, _name in spans for around in _around(_namespace_at(spans, start))} | {""}
        opened = {m.group(2) for m in USING.finditer(code)} | self.shared[self.project[f]]
        return own | opened | {f"{around}.{name}" for name in opened for around in own if around}   # `using Orders;` inside `Shop`

    def nearest(self, f: Path, files) -> set:
        """Of the files that declare one name, the ones the file can mean: its project's, else a referenced project's, else all."""
        files, home = set(files), self.project[f]
        for near in ({home}, self.references.get(home, set())):
            inside = {t for t in files if self.project[t] in near}
            if inside:
                return inside
        return files


def _groups(sets) -> list:
    """The sets merged wherever they share a file: a file with two partial types joins the files of both."""
    groups = []
    for files in sets:
        touching = [g for g in groups if g & files]
        groups = [g for g in groups if not g & files] + [set(files).union(*touching)]
    return groups


def node_of(f: Path, idx: Index) -> Path:
    """The file that stands for `f` in the graph: itself, or the shortest path among the files of its partial type."""
    return idx.node.get(f, f)


def _qualified(code: str, spaces: set, idx: Index) -> list:
    """The files of every type written with its namespace, in full or from a namespace the file is in."""
    out = []
    for chain in {re.sub(r"\s+", "", m.group(1)) for m in DOTTED.finditer(code)}:
        parts = chain.split(".")
        heads = [".".join(parts[:n]) for n in range(2, len(parts) + 1)]
        out += [idx.full[f"{around}.{head}".lstrip(".")] for head in heads for around in spaces if f"{around}.{head}".lstrip(".") in idx.full]
    return out


def _visible_files(names: set, table: dict, spaces: set) -> list:
    """Per name the table knows, the files that declare it somewhere the file can see."""
    return [[file for holder, file in table[name] if holder in spaces] for name in names & table.keys()]


def module_edges(f: Path, idx: Index) -> list:
    """The project files a C# file depends on (see the module docstring)."""
    code, spaces = idx.code[f], idx.visible(f)
    body = DECLARATIVE.sub("", code)
    words = set(Counter(WORD.findall(body)) - Counter(AFTER_DOT.findall(body)))   # `item.Brand` names a member, not the type `Brand`
    groups = _visible_files(words | {w + "Attribute" for w in words}, idx.types, spaces)
    groups += _visible_files(set(CALLED.findall(body)), idx.extensions, spaces) + _qualified(code, spaces, idx)
    found = {t for files in groups if files for t in idx.nearest(f, files)}
    return sorted(found - {f})
