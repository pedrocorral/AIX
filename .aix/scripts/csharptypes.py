"""Leaf over csharpunits: what type a C# name has, read from declarations, without a compiler.

Per file: the types it declares with their base lists, and every declaration `Type name` it writes: a field, a
property or the return type of a method is a member of the type around it, a parameter or a local belongs to the
unit around it. Over the files: the type of a dotted name (`order.Customer.Address`), one member at a time through
the base types.

  Order order            the type written
  var o = new Order()    the type constructed
  var o = repo.Find(id)  the return type `Find` declares in the type of `repo` (`Task<Order>` awaited is `Order`)
  var c = order.Customer the type the property declares
  foreach (var l in order.Lines)   the element of `List<Line>`, `IEnumerable<Line>`, `Line[]`
  using A = Shop.Orders.Order;     the alias

What no declaration says is not known: the result of a generic method, a lambda's parameter, a tuple, a type the
project does not declare. Names are not scoped inside a unit: two locals of one name in one method are one."""
import bisect, re
from collections import defaultdict
from pathlib import Path

import csharpunits
from codefiles import rel
from csharpedges import TYPE, _type_span
from graphmetrics import is_test

WORD = re.compile(r"[A-Za-z_]\w*")
G = r"(?:<(?:[^<>()]|<(?:[^<>()]|<[^<>()]*>)*>)*>)"   # the generic arguments of a call, nested three deep
INSIDE = r"(?:[^<>()]|<(?:[^<>()]|<[^<>()]*>)*>)*"
STEP = rf"\w+\s*{G}?\s*\??\s*\.\s*"   # one name before a dot: `order.`, `order?.`, `Link<Key, Value>.`
CHAIN = rf"(?:{STEP})*\w+"
DECLARED = re.compile(rf"(?<![\w.])([A-Z]\w*)(?:<({INSIDE})>)?\??(\[\])?\s+@?(\w+)\s*(?=[;=,){{]|\s+in\b)")   # `Order next =`, `List<Line> Lines {`, `Order o in`
RETURNS = re.compile(rf"(?<![\w.])([A-Z]\w*)(?:<({INSIDE})>)?\??(\[\])?\s*$")
VAR = re.compile(rf"\bvar\s+(\w+)\s*=\s*(?:await\s+)?(?:new\s+([A-Z]\w*)|\(\s*([A-Z]\w*)\s*{G}?\s*\??\s*\)\s*[\w(]|({CHAIN})\s*(?:{G}?\s*(\())?)")   # new, a cast, a name or a call
EACH = re.compile(rf"\bforeach\s*\(\s*var\s+(\w+)\s+in\s+({CHAIN})\s*\)")
ALIAS = re.compile(r"^[ \t]*(?:global\s+)?using\s+(\w+)\s*=\s*(?:[\w.]+\.)?(\w+)\s*;", re.M)   # `using Assert = Shop.Tests.XUnitAssert;`
BASES = re.compile(r"\s*:\s*(.*)", re.S)
HEAD = 600   # characters of a type's head read for its base list
AWAITED = {"Task", "ValueTask"}
MANY = {"List", "IList", "IEnumerable", "ICollection", "IReadOnlyList", "IReadOnlyCollection", "HashSet", "ISet", "Queue", "Stack", "IQueryable", "DbSet",
        "IAsyncEnumerable", "ObservableCollection", "Collection", "ImmutableArray", "ImmutableList"}
SELF = {"this", "base"}
DEPTH = 4   # base types followed to find an inherited member


def names(chain: str) -> list:
    """The names of a dotted name, without their generic arguments."""
    return WORD.findall(re.sub(G, "", chain))


def _kind(name: str, inner, array) -> tuple:
    """(type, many) of a written type: `Task<Order>` is an Order, `List<Order>` and `Order[]` are many of them."""
    first = WORD.search(inner or "")
    if array:
        return name, True
    if first and (name in AWAITED or name in MANY):
        return first.group(0), name in MANY
    return name, False


def _bases(code: str, pos: int) -> list:
    """The types after the `:` of a type's head, without their generic arguments."""
    head = re.split(r"[{;]", code[pos:pos + HEAD], maxsplit=1)[0]
    for _ in range(3):   # a primary constructor, a base call and generic arguments, nested a few deep
        head = re.sub(r"\([^()]*\)|<[^<>]*>", "", head)
    m = BASES.match(head)
    return WORD.findall(re.split(r"\bwhere\b", m.group(1))[0]) if m else []


class File:
    """One C# file: its units, the types it declares with their bases, the declared types of its members and locals."""
    def __init__(self, f: Path):
        self.f, self.rel, self.test = f, rel(f), is_test(rel(f))
        self.shaped, self.units = csharpunits.units(f.read_text(encoding="utf-8", errors="replace"))
        types = list(TYPE.finditer(self.shaped))
        self.bases = {m.group(2): _bases(self.shaped, m.end()) for m in types}
        self.spans = sorted(_type_span(self.shaped, m) for m in types)
        self.alias = dict(ALIAS.findall(self.shaped))
        self.outer = self._outermost()
        self.members, self.local, self.anywhere = {}, defaultdict(dict), {}
        self._declarations()

    def node(self, unit: dict) -> str:
        return f"{self.rel}:{unit['name']}"

    def own(self, unit: dict) -> str:
        """The unit's code without the local functions inside it: they are nodes of their own."""
        text = self.shaped[unit["brace"]:unit["end"] + 1]
        for other in [o for o in self.units if unit["brace"] < o["start"] and o["end"] <= unit["end"] and o["callable"]]:
            a, b = other["start"] - unit["brace"], other["end"] + 1 - unit["brace"]
            text = text[:a] + " " * (b - a) + text[b:]
        return text

    def _outermost(self) -> list:
        """(start, end) of the units no other unit holds, by position, each from its name on: what it returns is
        written before the name and is the type's, its parameters and its body are its own."""
        out = []
        for unit in sorted(self.units, key=lambda u: u["name_pos"]):
            if not out or unit["name_pos"] > out[-1][1]:
                out.append((unit["name_pos"], unit["end"]))
        return out

    def around(self, pos: int):
        """The outermost unit a position is in, as (start, end), or None between units."""
        i = bisect.bisect_right(self.outer, (pos, len(self.shaped) + 1)) - 1
        return self.outer[i] if i >= 0 and pos <= self.outer[i][1] else None

    def type_at(self, pos: int) -> str:
        return next((name for start, end, name in reversed(self.spans) if start < pos < end), "")

    def _declarations(self):
        for m in DECLARED.finditer(self.shaped):
            unit, kind = self.around(m.start()), _kind(m.group(1), m.group(2), m.group(3))
            self.anywhere.setdefault(m.group(4), kind)
            if unit:
                self.local[unit][m.group(4)] = kind
            else:
                self.members[self.type_at(m.start()), m.group(4)] = kind
        for unit in self.units:   # what a method returns, what a property with a body holds
            m = RETURNS.search(self.shaped[unit["declared"]:unit["name_pos"]])
            if m:
                self.members[unit["type"], unit["fname"]] = _kind(m.group(1), m.group(2), m.group(3))


class Types:
    """The types of the project: their bases, what derives from them, the declared type of each member."""
    def __init__(self, files: list):
        self.bases, self.derived, self.members, self.known = defaultdict(set), defaultdict(set), {}, {}
        for fx in files:
            self.members.update(fx.members)
            for kind, bases in fx.bases.items():
                self.bases[kind] |= set(bases)   # a type without a base list is a type too
        for kind, base in [(kind, base) for kind, bases in self.bases.items() for base in bases]:
            self.derived[base].add(kind)
        self.names = set(self.bases)

    def member(self, kind: str, name: str, depth: int = DEPTH):
        """(type, many) the member `kind.name` declares, its own or an inherited one, or None."""
        found = self.members.get((kind, name))
        for base in self.bases.get(kind, ()) if depth and not found else ():
            found = found or self.member(base, name, depth - 1)
        return found

    def locals(self, fx: File, unit: dict) -> dict:
        """{name: (type, many)} for the parameters and locals of the unit and of the units around it."""
        span = fx.around(unit["name_pos"])
        if (fx.rel, span) not in self.known:
            known = self.known[fx.rel, span] = dict(fx.local.get(span, {}))
            inferred = sorted([(m.start(), m) for rx in (VAR, EACH) for m in rx.finditer(fx.shaped, span[0], span[1])], key=lambda p: p[0])
            for _pos, m in inferred:
                kind = self._inferred(m, fx, unit["type"], known)
                if kind:
                    known[m.group(1)] = kind
        return self.known[fx.rel, span]

    def _inferred(self, m, fx: File, home: str, known: dict):
        """The type a `var` takes from its initialiser, or a loop variable from what it runs over."""
        if m.re is EACH:
            return self._element(names(m.group(2)), fx, home, known)
        if m.group(2) or m.group(3):
            return m.group(2) or m.group(3), False
        chain = names(m.group(4))
        if not m.group(5):
            return self._walk(chain, fx, home, known)
        receiver = self._walk(chain[:-1], fx, home, known) if chain[:-1] else (home, False)
        return self.member(receiver[0], chain[-1]) if receiver and not receiver[1] else None

    def _element(self, chain: list, fx: File, home: str, known: dict):
        kind = self._walk(chain, fx, home, known)
        return (kind[0], False) if kind and kind[1] else None

    def _first(self, name: str, fx: File, home: str, known: dict):
        if name in SELF:
            return home, False
        found = known.get(name) or self.member(home, name)
        if found:
            return found
        name = fx.alias.get(name, name)
        return (name, False) if name in self.names else fx.anywhere.get(name)   # last, what the file calls so elsewhere: a lambda's parameter

    def _walk(self, chain: list, fx: File, home: str, known: dict):
        """(type, many) of a dotted name, one member at a time; None where a step is not a type of the project."""
        kind = self._first(chain[0], fx, home, known) if chain else None   # `var n = 5` names nothing
        for name in chain[1:]:
            kind = self.member(kind[0], name) if kind and not kind[1] else None
            kind = kind or ((name, False) if name in self.names else None)   # a nested type, a type after its namespace
        return kind

    def of(self, fx: File, unit: dict, chain: list):
        """The project type a dotted name stands for inside a unit, None when no declaration says or it is many."""
        kind = self._walk(chain, fx, unit["type"], self.locals(fx, unit))
        return kind[0] if kind and not kind[1] and kind[0] in self.names else None
