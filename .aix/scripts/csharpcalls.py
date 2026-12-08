"""Leaf over csharpunits: the C# call graph and dead C# methods, by names and declared types, without a compiler.

A node is a unit of `csharpunits` (`file:Type.Member`; overloads share one). A call resolves when its receiver says
which type it is on:

  Helper(x)           a local function of the unit, a method of its type (any part of a partial type) or of a base type
  this.M() base.M()   the type, then its base types
  Type.M()            a static call on a project type
  _repo.M() order.M() the receiver is a field, parameter or local whose declared type is a project type (`Repo _repo`,
                      `var r = new Repo(...)`); for an interface, the method of every type that implements it
  new Type(...)       the constructor, when the type declares one
  x.AddOrders()       an extension method of the project, when nothing else matched

What is not resolved is no arc: a receiver that is an expression (`a.B.C()`), a type only the compiler can infer.

Dead methods follow the Python rule by tokens (see deadtokens): a method or local function whose name no C# file
and no page (`.cshtml`, `.razor`, `.xaml`) writes outside its definition is a candidate, unless something that is
not code calls it: a test or entry file, an attribute above it (`[HttpGet]`, `[Fact]`), `override`, an explicit
interface member, a public member of a type that has a base type the project does not declare (it may implement
it), a constructor, an operator, `Main`, `Dispose`. Name-based and conservative."""
import re
from collections import Counter, defaultdict
from pathlib import Path

import csharpunits
from codefiles import ROOT, rel, source_files
from csharpedges import EXTENSION, TYPE
from graphmetrics import is_test
from pyfuncgraph import RESOLUTION

WORD = re.compile(r"[A-Za-z_]\w*")
BARE = re.compile(r"(?<![\w.])@?([A-Za-z_]\w*)\s*(?:<[^<>()]*>)?\s*\(")
RECEIVER = re.compile(r"(?<![\w.])@?(\w+)\s*\??\s*\.\s*(\w+)\s*(?:<[^<>()]*>)?\s*\(")
NEW = re.compile(r"\bnew\s+([A-Z]\w*)\s*(?:<[^<>()]*>)?\s*\(")
DECLARED = re.compile(r"(?<![\w.])([A-Z]\w*)(?:<[^<>()]*>)?\??\s+@?(\w+)\s*(?=[;=,)])")   # `OrderRepository repository,` `Order next =`
CREATED = re.compile(r"\bvar\s+(\w+)\s*=\s*new\s+([A-Z]\w*)\b")
BASES = re.compile(r"\s*:\s*(.*)", re.S)
HEAD = 600   # characters of a type's head read for its base list
ATTRIBUTE = re.compile(r"\[\s*\w[^\]\n]*\]")
ENTRY = re.compile(r"\bstatic\s+(?:async\s+)?(?:void|int|Task(?:<int>)?)\s+Main\s*\(|\[\s*(?:assembly|module)\s*:|^[ \t]*global\s+using\b"
                   r"|\[\s*(?:ApiController|Route|TestClass|TestFixture|Collection|CollectionDefinition|Fact|Theory|Test|TestMethod|Export|"
                   r"DbContext|Migration|GlobalSetup|Benchmark|MemoryDiagnoser|Generator|DiagnosticAnalyzer|JsonSerializable|Activity|Application|Register|Service|"
                   r"BroadcastReceiver)\b"
                   r"|:\s*[^{;]*\b(?:ControllerBase|Controller|PageModel|ComponentBase|Hub|DbContext|BackgroundService|IHostedService|Profile|"
                   r"Migration|ViewComponent|TagHelper|IMiddleware|IEntityTypeConfiguration|AbstractValidator|IRequestHandler|INotificationHandler|"
                   r"IConsumer|IHealthCheck|IAuthorizationHandler|AuthorizationHandler|Attribute|IDesignTimeDbContextFactory|Application)\b", re.M)
IMPLICIT = {"Main", "Dispose", "DisposeAsync", "ToString", "Equals", "GetHashCode", "Configure", "ConfigureServices", "Invoke", "InvokeAsync",
            "GetEnumerator", "CompareTo", "Deconstruct", "Add"}   # the runtime, the language or the host calls them by name
SELF = {"this", "base"}
NOT_CALLS = set(csharpunits.KEYWORDS) | {"nameof", "typeof", "sizeof", "default", "checked", "unchecked", "await", "throw", "return"}
PAGES = (".cshtml", ".razor", ".xaml", ".aspx", ".ascx")
DEPTH = 4   # base types followed to find an inherited method


def is_entry(f: Path) -> bool:
    """A C# file something outside the code starts or loads: `Main`, top-level statements, an assembly attribute, a
    controller, a hosted service, a test class, a handler a container finds by its interface."""
    code = csharpunits.mask(f.read_text(encoding="utf-8", errors="replace"))
    return bool(ENTRY.search(code)) or _top_level_statements(code)


def named_in_pages(nodes, roots) -> set:
    """The C# files that declare a type a page names (`x:Class="Shop.MainPage"`, `<local:HasCountConverter/>`,
    `@inject OrderState`): the page loads them, no code has to."""
    words = set(_page_words(roots))
    files = [n for n in nodes if n.endswith(".cs") and (ROOT / n).is_file()]
    return {n for n in files if words & {m.group(2) for m in TYPE.finditer(csharpunits.mask((ROOT / n).read_text(encoding="utf-8", errors="replace")))}} if words else set()


def _top_level_statements(code: str) -> bool:
    """Code outside every type: the program of a project without `Main`."""
    return not TYPE.search(code) and bool(re.search(r"^[ \t]*(?!using\b|namespace\b|global\b|\[)\w[^\n]*;", code, re.M))


class _File:
    """One C# file: its units, the types it declares with their base lists, the declared type of its names."""
    def __init__(self, f: Path):
        self.f, self.rel, self.test = f, rel(f), is_test(rel(f))
        self.shaped, self.units = csharpunits.units(f.read_text(encoding="utf-8", errors="replace"))
        self.bases = {m.group(2): _bases(self.shaped, m.end()) for m in TYPE.finditer(self.shaped)}
        self.holds = {name: kind for kind, name in DECLARED.findall(self.shaped)} | dict(CREATED.findall(self.shaped))

    def node(self, unit: dict) -> str:
        return f"{self.rel}:{unit['name']}"

    def own(self, unit: dict) -> str:
        """The unit's code without the local functions inside it: they are nodes of their own."""
        text = self.shaped[unit["brace"]:unit["end"] + 1]
        for other in [o for o in self.units if unit["brace"] < o["start"] and o["end"] <= unit["end"] and o["callable"]]:
            a, b = other["start"] - unit["brace"], other["end"] + 1 - unit["brace"]
            text = text[:a] + " " * (b - a) + text[b:]
        return text


def _bases(code: str, pos: int) -> list:
    """The types after the `:` of a type's head, without their generic arguments."""
    head = re.split(r"[{;]", code[pos:pos + HEAD], maxsplit=1)[0]
    for _ in range(3):   # a primary constructor, a base call and generic arguments, nested a few deep
        head = re.sub(r"\([^()]*\)|<[^<>]*>", "", head)
    m = BASES.match(head)
    return WORD.findall(re.split(r"\bwhere\b", m.group(1))[0]) if m else []


class _Index:
    """(type, member) -> nodes over every file; who implements or extends a type; the extension methods by name."""
    def __init__(self, files: list):
        self.defs, self.bases, self.derived, self.extensions = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
        for fx in files:
            self._add(fx)
        for kind, base in [(kind, base) for kind, bases in self.bases.items() for base in bases]:
            self.derived[base].add(kind)
        self.types = set(self.bases) | {kind for kind, _name in self.defs}

    def _add(self, fx: _File):
        for unit in [u for u in fx.units if u["callable"]]:
            self.defs[unit["type"], unit["fname"]].add(fx.node(unit))
        for kind, bases in fx.bases.items():
            self.bases[kind] |= set(bases)   # a type without a base list is a type too
        for m in EXTENSION.finditer(fx.shaped):
            self.extensions[m.group(1)] |= {fx.node(u) for u in fx.units if u["fname"] == m.group(1)}

    def method(self, kind: str, name: str, depth: int = DEPTH) -> set:
        """The nodes `kind.name(...)` can run: the type's own, an inherited one, or what implements it for an interface."""
        found = set(self.defs.get((kind, name), ()))
        if found or not depth:
            return found
        for base in self.bases.get(kind, ()):
            found |= self.method(base, name, depth - 1)
        return found or {n for sub in self.derived.get(kind, ()) for n in self.defs.get((sub, name), ())}


def _receiver_type(receiver: str, fx: _File, unit: dict, idx: _Index):
    """The project type a receiver stands for, None when nothing here says."""
    if receiver in SELF:
        return unit["type"]
    if receiver in idx.types:
        return receiver
    held = fx.holds.get(receiver)
    return held if held in idx.types else None


def _calls(fx: _File, unit: dict, idx: _Index):
    """The nodes each call of the unit resolves to, for every call that can be on project code."""
    own = fx.own(unit)
    yield from _receiver_calls(own, fx, unit, idx)
    yield from (idx.defs[m.group(1), m.group(1)] for m in NEW.finditer(own) if (m.group(1), m.group(1)) in idx.defs)
    for m in BARE.finditer(own):
        constructed = own[max(m.start() - len("new "), 0):m.start()].endswith("new ")
        targets = idx.method(unit["type"], m.group(1)) if m.group(1) not in NOT_CALLS and not constructed else None
        if targets:
            yield targets   # a bare name that is no method of the type is a delegate, a local or inherited from a library


def _receiver_calls(own: str, fx: _File, unit: dict, idx: _Index):
    for m in RECEIVER.finditer(own):
        kind = _receiver_type(m.group(1), fx, unit, idx)
        if kind:
            yield idx.method(kind, m.group(2))
        elif m.group(2) in idx.extensions:
            yield idx.extensions[m.group(2)]


def _files(paths: list) -> list:
    return [_File(f) for f in source_files(paths) if f.suffix == ".cs"]


def function_graph(paths: list) -> tuple:
    """(nodes, edges) over the C# units under `paths`; RESOLUTION is added to, not reset."""
    files = _files(paths)
    idx = _Index(files)
    nodes, edges = set(), set()
    for fx in files:
        for unit in fx.units:
            nodes.add(fx.node(unit))
            for targets in _calls(fx, unit, idx):
                RESOLUTION["seen"] += 1
                RESOLUTION["matched"] += bool(targets)
                edges |= {(fx.node(unit), t) for t in targets if t != fx.node(unit)}
    return nodes, edges


# ---- dead -------------------------------------------------------------------------------------------------------

def _page_words(paths: list) -> Counter:
    """Identifiers in Razor and XAML pages: `@onclick="Save"` and `Click="OnSave"` call methods by name."""
    out = Counter()
    for base in [ROOT / p if not Path(p).is_absolute() else Path(p) for p in paths]:
        for f in (base.rglob("*") if base.is_dir() else []):
            if f.suffix in PAGES and f.is_file():
                out.update(WORD.findall(f.read_text(encoding="utf-8", errors="replace")))
    return out


def _called_from_outside(fx: _File, unit: dict, idx: _Index) -> bool:
    """What code never names and still runs: see the module docstring."""
    head = fx.shaped[unit["declared"]:unit["brace"]]
    above = fx.shaped[fx.shaped.rfind("\n", 0, max(fx.shaped.rfind("\n", 0, unit["declared"]), 0)) + 1:unit["declared"]]
    name, kind = unit["fname"], unit["type"]
    if name in IMPLICIT or name == kind or name.startswith(("operator", "~")) or _marked(head, above, name):
        return True
    outside = [b for b in idx.bases.get(kind, ()) if b not in idx.types]
    return bool(outside) and bool(re.search(r"\bpublic\b", head))


def _marked(head: str, above: str, name: str) -> bool:
    """An attribute on the method, `override`, `extern`, `partial`, or an explicit interface member `IFoo.Bar(`."""
    if ATTRIBUTE.search(above) or ATTRIBUTE.match(head.strip()) or re.search(r"\b(?:override|extern|partial)\b", head):
        return True
    return bool(re.search(rf"\.\s*{re.escape(name)}\s*(?:<[^<>()]*>)?\s*\(", head))


def _usage(files: list, paths: list) -> tuple:
    """(how often each name is written, how often it is defined) over the C# files and the pages."""
    seen, defined = _page_words(paths), Counter()
    for fx in files:
        seen.update(WORD.findall(fx.shaped))
        defined.update(u["fname"] for u in fx.units if u["callable"])
    return seen, defined


def dead_functions(paths: list, entry) -> list:
    """[(file:Type.Member, line, public)] for the C# methods and local functions nothing names; `entry(path)` says
    which files are live by convention (deadcode.is_entry_module)."""
    files = _files(paths)
    idx = _Index(files)
    seen, defined = _usage(files, paths)
    dead = []
    for fx, unit in [(fx, u) for fx in files if not fx.test and not entry(fx.rel) for u in fx.units if u["callable"]]:
        if seen[unit["fname"]] - defined[unit["fname"]] <= 0 and not _called_from_outside(fx, unit, idx):
            public = bool(re.search(r"\b(?:public|protected|internal)\b", fx.shaped[unit["declared"]:unit["brace"]]))
            dead.append((fx.node(unit), fx.shaped.count("\n", 0, unit["name_pos"]) + 1, public))
    return sorted(dead)
