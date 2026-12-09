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

import csharpedges, csharpunits
from codefiles import ROOT, source_files
from csharpedges import EXTENSION, PARENTHESIS, TYPE, _closing
from csharptypes import CHAIN, File, G, STEP, Types, WORD, names
from pyfuncgraph import RESOLUTION

BARE = re.compile(rf"(?<![\w.])@?([A-Za-z_]\w*)\s*{G}?\s*\(")
RECEIVER = re.compile(rf"(?<![\w.])@?((?:{STEP})+)(\w+)\s*{G}?\s*\(")   # `repo.Find(`, `order.Customer.Greet(`
MEMBER = re.compile(rf"(?<![\w.])@?((?:{STEP})+)([A-Za-z_]\w*)\b(?!\s*(?:\(|{G}\s*\(|\.))(\s*=(?!=))?")   # `order.Total`, `order.Total = x`, `service.Handle` not called
INDEXED = re.compile(rf"(?<![\w.])@?({CHAIN})\s*\??\s*\[")
NAMED = re.compile(rf"(?<![\w.@])([A-Za-z_]\w*)\b(?!\s*(?:\(|{G}\s*\(|[\w.@]))(\s*=(?!=))?")   # a word that is no call, no receiver and no type of a declaration
NEW = re.compile(rf"\bnew\s+([A-Z]\w*)\s*{G}?\s*\(")
SET = re.compile(r"[(,]\s*(\w+)\s*=(?![=>])")   # `Name = value` inside an object initialiser: the shaped text writes its braces as parentheses
INITIALISER = re.compile(r":\s*(base|this)\s*\(")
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


class _Index:
    """(type, member) -> nodes over every file, methods and properties apart; the extension methods by name; the
    types of the project (csharptypes) and which files a type name means from a given file (csharpedges)."""
    def __init__(self, files: list):
        self.defs, self.props, self.extensions = defaultdict(set), defaultdict(set), defaultdict(set)
        self.where, self.owner, self.known, self.meant, self.sighted = {}, {}, {}, {}, {}
        for fx in files:
            self._add(fx)
        self.types = Types(files)
        self.declared = csharpedges.Index([fx.f for fx in files])

    def _add(self, fx: File):
        for unit in fx.units:
            (self.defs if unit["callable"] else self.props)[unit["type"], unit["fname"]].add(fx.node(unit))
            self.where[fx.node(unit)], self.owner[fx.node(unit)] = fx.f, unit["type"]
        for m in EXTENSION.finditer(fx.shaped):
            self.extensions[m.group(1)] |= {fx.node(u) for u in fx.units if u["fname"] == m.group(1)}

    def method(self, kind: str, name: str, on_type: bool = False) -> set:
        """The methods `kind.name(...)` can run; called on the type's name it is static and nothing below takes its place."""
        return self._inherited(self.defs, kind, name, DEPTH) if on_type else self._member(self.defs, kind, name)

    def extension(self, f: Path, name: str) -> set:
        """The extension methods of that name in a namespace the file sees; all of them when none is in sight."""
        if (f, name) not in self.sighted:
            visible = self.declared.visible(f)
            homes = {t for kind in {self.owner[n] for n in self.extensions[name]} for holder, t in self.declared.types.get(kind, []) if holder in visible}
            self.sighted[f, name] = {n for n in self.extensions[name] if self.where[n] in homes} or self.extensions[name]
        return self.sighted[f, name]

    def property(self, kind: str, name: str, written: bool) -> set:
        """The accessor a use of `kind.name` runs: the setter when it is assigned, else the getter or the expression body."""
        return {n for n in self._member(self.props, kind, name) if n.endswith((".set", ".init")) == written or not n.endswith((".get", ".set", ".init"))}

    def _member(self, table: dict, kind: str, name: str) -> set:
        """The nodes `kind.name` can run: the type's own and the inherited ones (an overload may be in either), and
        what overrides or implements it in the types below (the call is bound to one, the object decides at run time)."""
        key = (id(table), kind, name)
        if key not in self.known:
            self.known[key] = self._inherited(table, kind, name, DEPTH) | self._below(table, kind, name)
        return self.known[key]

    def _inherited(self, table: dict, kind: str, name: str, depth: int) -> set:
        found = set(table.get((kind, name), ()))
        for base in self.types.bases.get(kind, ()) if depth and not found else ():   # the nearest declaration is the one bound
            found |= self._inherited(table, base, name, depth - 1)
        return found

    def _below(self, table: dict, kind: str, name: str) -> set:
        found, seen, todo = set(), {kind}, list(self.types.derived.get(kind, ()))
        while todo:
            sub = todo.pop()
            if sub not in seen:
                seen.add(sub); found |= table.get((sub, name), set()); todo += self.types.derived.get(sub, ())
        return found

    def _meant(self, f: Path, kind: str):
        """The files whose type `kind` the file `f` can mean: where `f` itself declares it, else in a namespace `f`
        sees, the nearest project first; None when none is in sight."""
        if (f, kind) not in self.meant:
            declared = self.declared.types.get(kind, [])
            visible = {holder for holder, t in declared if t == f} or self.declared.visible(f)
            files = {t for holder, t in declared if holder in visible}
            self.meant[f, kind] = self.declared.nearest(f, files) if files else None
        return self.meant[f, kind]

    def seen_from(self, f: Path, kind: str, nodes: set) -> set:
        """Of the nodes, the ones of a `kind` the file `f` can mean, and what a type below overrides; all of them when
        no `kind` is in sight (a nested type named through its holder, a type the compiler alone can place)."""
        files = self._meant(f, kind)
        return {n for n in nodes if self.owner[n] != kind or self.where[n] in files} if files else nodes


def _calls(fx: File, unit: dict, idx: _Index):
    """The nodes each call of the unit resolves to, for every call that can be on project code."""
    own = fx.own(unit)
    yield from _receiver_calls(own, fx, unit, idx)
    yield from _members(own, fx, unit, idx)
    yield from _constructed(own, fx, unit, idx)
    yield from _named(own, fx, unit, idx)
    for m in BARE.finditer(own):
        constructed = own[max(m.start() - len("new "), 0):m.start()].endswith("new ")
        targets = idx.method(unit["type"], m.group(1)) if m.group(1) not in NOT_CALLS and not constructed else None
        if targets:
            yield idx.seen_from(fx.f, unit["type"], targets)   # a bare name that is no method of the type is a delegate, a local or inherited from a library


def _read_on_the_way(chain: list, fx: File, unit: dict, idx: _Index):
    """The properties a dotted name reads before its last member: `order.Customer` in `order.Customer.Greet()`."""
    for i in range(0 if chain[0] not in idx.types.locals(fx, unit) else 1, len(chain)):
        kind = idx.types.of(fx, unit, chain[:i]) if i else unit["type"]   # the first name can be a property of the unit's own type
        targets = idx.property(kind, chain[i], False) if kind else set()
        if targets:
            yield idx.seen_from(fx.f, kind, targets)


def _receiver_calls(own: str, fx: File, unit: dict, idx: _Index):
    """`x.M(...)` and `a.b.M(...)` for a receiver whose type a declaration gives; an extension method otherwise."""
    for m in RECEIVER.finditer(own):
        chain = names(m.group(1))
        yield from _read_on_the_way(chain, fx, unit, idx)
        kind = idx.types.of(fx, unit, chain)
        on_type = kind == fx.alias.get(chain[-1], chain[-1]) and chain[-1] not in idx.types.locals(fx, unit)
        targets = idx.seen_from(fx.f, kind, idx.method(kind, m.group(2), on_type)) if kind else set()
        if targets or kind or m.group(2) in idx.extensions:
            yield targets or (idx.extension(fx.f, m.group(2)) if m.group(2) in idx.extensions else set())   # no such method on the type: an extension method


def _members(own: str, fx: File, unit: dict, idx: _Index):
    """`x.Total`, `x.Total = v`, `x.M` (named, not called) and `x[i]` for a receiver whose type is known."""
    for m in MEMBER.finditer(own):
        chain = names(m.group(1))
        yield from _read_on_the_way(chain, fx, unit, idx)
        kind = idx.types.of(fx, unit, chain)
        targets = idx.property(kind, m.group(2), bool(m.group(3))) | idx.method(kind, m.group(2)) if kind else set()
        if targets:
            yield idx.seen_from(fx.f, kind, targets)
    for chain in [names(m.group(1)) for m in INDEXED.finditer(own)]:
        kind = idx.types.of(fx, unit, chain)
        if kind and idx.property(kind, "this", False):
            yield idx.seen_from(fx.f, kind, idx.property(kind, "this", False))


def _set_at_birth(own: str, pos: int, kind: str, idx: _Index):
    """The setters `new Type(...) { Name = v }` runs: the names assigned in the brackets after `new Type`, the
    arguments' own and the initialiser's (an argument is named with `:`, so `Name =` there is no argument)."""
    for _ in range(2):
        end = _closing(own, pos, PARENTHESIS)
        yield from (targets for targets in (idx.property(kind, name, True) for name in SET.findall(own, pos, end)) if targets)
        pos = len(own) - len(own[end + 1:].lstrip())
        if not own.startswith("(", pos):
            return


def _constructed(own: str, fx: File, unit: dict, idx: _Index):
    """`new Type(...)`, `new Type { Name = v }` (the setters too), and what a constructor hands on to: `: base(...)`."""
    for m in NEW.finditer(own):
        kind = m.group(1)
        if (kind, kind) in idx.defs:
            yield idx.seen_from(fx.f, kind, idx.defs[kind, kind])
        for targets in _set_at_birth(own, m.end() - 1, kind, idx) if kind in idx.types.names else ():
            yield idx.seen_from(fx.f, kind, targets)
    handed = INITIALISER.search(fx.shaped, unit["name_pos"], unit["brace"]) if unit["fname"] == unit["type"] else None
    for base in idx.types.bases.get(unit["type"], ()) if handed and handed.group(1) == "base" else ():
        if (base, base) in idx.defs:
            yield idx.seen_from(fx.f, base, idx.defs[base, base])


def _named(own: str, fx: File, unit: dict, idx: _Index):
    """A member of the unit's own type named and not called: a property read or written, a method handed on (`Select(Map)`)."""
    known = idx.types.locals(fx, unit)
    for m in NAMED.finditer(own):
        if m.group(1) not in NOT_CALLS and m.group(1) not in known and m.group(1) != unit["type"]:   # the type's own name is no call of its constructor
            targets = idx.property(unit["type"], m.group(1), bool(m.group(2))) | idx.method(unit["type"], m.group(1))
            if targets:
                yield idx.seen_from(fx.f, unit["type"], targets)


def _files(paths: list) -> list:
    return [File(f) for f in source_files(paths) if f.suffix == ".cs"]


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


def _called_from_outside(fx: File, unit: dict, idx: _Index) -> bool:
    """What code never names and still runs: see the module docstring."""
    head = fx.shaped[unit["declared"]:unit["brace"]]
    above = fx.shaped[fx.shaped.rfind("\n", 0, max(fx.shaped.rfind("\n", 0, unit["declared"]), 0)) + 1:unit["declared"]]
    name, kind = unit["fname"], unit["type"]
    if name in IMPLICIT or name == kind or name.startswith(("operator", "~")) or _marked(head, above, name):
        return True
    outside = [b for b in idx.types.bases.get(kind, ()) if b not in idx.types.names]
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
