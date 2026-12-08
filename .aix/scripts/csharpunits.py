"""Leaf: the units of a C# file, the pieces `aix code style` measures one by one, found without a parser.

A unit is a method, a constructor, a finaliser, an operator, a property or event accessor with a body (`Total.get`)
or a local function; an expression body (`=> expr;`) is a body too. A lambda stays in the unit that holds it.
`units(text)` returns the shaped text and the units. The shaped text is the masked text (csharplex) with what
would mislead a brace-and-token reader rewritten in place, same length:
- a brace that is not a block (object, collection and array initialisers, `switch` and `with` expressions,
  property patterns, anonymous types) becomes a parenthesis, so every brace left opens a block;
- an expression body becomes `{ expr}`, so every unit has a brace body;
- the `?` of a nullable type (`string? name`, `List<int?>`) and of `x?[i]` goes, so every `?` left is a ternary;
- `foreach` is written `for`.
One pass over the tokens with a stack of levels (namespace, type, enum, property, body, block, lambda, expression):
what a brace opens is decided from the text since the last `;`, `{` or `}` of its level (its head)."""
import itertools, re
from csharplex import mask

TOKEN = re.compile(r"//[^\n]*|/\*.*?\*/|\"[^\"]*\"|'[^']*'|@?[A-Za-z_]\w*|=>|\?\?=?|\?\.|::|[=!<>]=|\d[\w.]*|[^\s\w]", re.S)
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
KEYWORDS = set("""if else for foreach while do switch case default try catch finally using lock fixed checked unchecked
unsafe return throw new await yield goto break continue when in is as not and or var typeof nameof sizeof default
delegate stackalloc base this""".split())
CONTROL = {"if", "while", "for", "foreach", "switch", "using", "lock", "catch", "fixed", "when"}
BLOCK_WORDS = {"else", "try", "finally", "do", "checked", "unchecked", "unsafe", "catch"}
EXPRESSION_WORDS = {"new", "null", "true", "false", "await", "default", "typeof", "nameof", "sizeof", "checked", "unchecked", "throw", "stackalloc"}
NULLABLE_NEXT = set(">,)];={")
TYPE_DECL = re.compile(r"\s*(?:(?:public|private|protected|internal|static|abstract|sealed|partial|readonly|ref|unsafe|new|file)\s+)*"
                       r"(namespace|enum|record\s+struct|record\s+class|class|struct|interface|record)\s+@?([\w.]+)")
ACCESSOR = re.compile(r"(?:^|\s)(get|set|init|add|remove)$")
DELEGATE = re.compile(r"\bdelegate\s*(?:\((?:[^()]|\([^()]*\))*\))?$")
WHERE = re.compile(r"\bwhere\s+\w+\s*:.*$", re.S)
CTOR_INIT = re.compile(r":\s*(?:base|this)$")
OPERATOR = re.compile(r"\boperator\b\s*(.*)$", re.S)
NEW = re.compile(r"\bnew\s*(?:[\w.:]+\s*(?:<.*>)?\s*(?:\[[^\]]*\]\s*)*)?\??$", re.S)
NAME = re.compile(r"((?:~\s*)?@?\w+)$")
TEST_ATTRIBUTE = re.compile(r"\[\s*(?:Fact|Theory|Test|TestCase|TestMethod|DataTestMethod|SetUp|TearDown|OneTimeSetUp|OneTimeTearDown|TestInitialize|TestCleanup)\b")
SWITCH = re.compile(r"\bswitch$")
VISIBLE = re.compile(r"\b(?:public|protected|internal)\b")
AFTER_QUESTION = re.compile(r"\s*(\S)(\w*)")
TAIL = 200        # characters read before a brace inside an expression: a table of 10 000 rows is one statement
LOOKAHEAD = 400   # tokens read after a `?` to find the `:` of a ternary
OPEN, CLOSE = "([{", ")]}"


def _tokens(text: str, start: int = 0):
    """The tokens from `start` on, comments left out."""
    return (m for m in TOKEN.finditer(text, start) if m.group(0)[:2] not in ("//", "/*"))


# ---- heads ------------------------------------------------------------------------------------------------------

def _quiet(head: str) -> str:
    """The head with comments and leading attributes blanked, position by position, and trailing blanks cut."""
    head = COMMENT.sub(lambda m: " " * len(m.group(0)), head)
    i = len(head) - len(head.lstrip())
    while head.startswith("[", i):
        end = _match(head, i, 1)
        if end < 0:
            break
        head = head[:i] + " " * (end + 1 - i) + head[end + 1:]
        i = len(head) - len(head.lstrip())
    return head.rstrip()


def _match(text: str, i: int, step: int) -> int:
    """Index of the bracket that pairs with the one at `i`, reading forwards (step 1) or backwards (-1); -1 if none."""
    depth, j = 0, i
    while 0 <= j < len(text):
        depth += (text[j] in OPEN) - (text[j] in CLOSE)
        if depth == 0:
            return j
        j += step
    return -1


def _without_generics(before: str) -> str:
    """`Get<T>` -> `Get`: the type arguments at the end of a name are not part of it."""
    if not before.endswith(">"):
        return before
    depth = 0
    for j in range(len(before) - 1, -1, -1):
        depth += (before[j] == ">") - (before[j] == "<")
        if depth == 0:
            return before[:j].rstrip()
    return before


def callable_head(head: str):
    """(name, index of the name, what precedes it, the parameter list) for a head that ends with a parameter list,
    constraints and a constructor initialiser (`: base(x)`) aside; None for anything else. `operator +` and `~Type`
    are names."""
    head = WHERE.sub("", head).rstrip()
    if not head.endswith(")"):
        return None
    opened = max(_match(head, len(head) - 1, -1), 0)
    before, params = head[:opened].rstrip(), head[opened:]
    init = CTOR_INIT.search(before)
    if init:
        return callable_head(before[:init.start()])
    op = OPERATOR.search(before)
    if op:
        return "operator " + " ".join(op.group(1).split()), op.start(), before[:op.start()], params
    m = NAME.search(_without_generics(before))
    if not m:
        return None
    name = re.sub(r"[\s@]", "", m.group(1))
    return (name, m.start(), before[:m.start()], params) if name not in KEYWORDS else None


def _local_function(head: str):
    """A callable head inside a body whose name follows a return type: `int Add(int a, int b)`, never a call."""
    found = callable_head(head)
    if not found:
        return None
    words = re.findall(r"@?\w+", found[2])
    typed = found[2].rstrip()[-1:].isalnum() or found[2].rstrip()[-1:] in ("_", ">", "]", ")", "?")
    if not words or not typed or words[0] in KEYWORDS or words[-1] in KEYWORDS or "=" in found[2]:
        return None
    return found


def _member_name(head: str):
    """(name, index) of a property, an indexer (`this`) or an event from its head."""
    plain = head
    if plain.endswith("]"):
        plain = plain[:max(_match(plain, len(plain) - 1, -1), 0)].rstrip()
    m = NAME.search(plain)
    return (re.sub(r"[\s@~]", "", m.group(1)), m.start()) if m else ("", 0)


def _statement_brace(head: str) -> str:
    """What a brace inside a body opens when it is neither a lambda nor a local function: a block or an expression."""
    if not head or head.endswith(":"):
        return "block"   # a nested block, or the block of a `case 1:` section
    if head.endswith(")"):
        before = head[:max(_match(head, len(head) - 1, -1), 0)].rstrip()
        word = re.search(r"(\w+)$", before)
        control = word and word.group(1) in CONTROL
        return "block" if control or not NEW.search(before) else "expr"   # `new Order(id) { Total = 1 }`
    word = re.search(r"(\w+)$", head)
    return "block" if word and word.group(1) in BLOCK_WORDS else "expr"


# ---- the `?` ----------------------------------------------------------------------------------------------------

def _ternary(text: str, pos: int) -> bool:
    """True when the `?` at `pos` opens a conditional expression; False for a nullable type or `x?[i]`."""
    if text[pos + 1:pos + 2] == "[" and not text[pos - 1:pos].isspace():
        return False
    m = AFTER_QUESTION.match(text, pos + 1)
    if not m or m.group(1) in NULLABLE_NEXT:
        return False
    first = m.group(1)
    if not (first.isalpha() or first == "_") or first + m.group(2) in EXPRESSION_WORDS:
        return True   # a literal, a parenthesis, a unary operator, `new`: an expression starts here
    return _colon_follows(text, m.start(1))


def _colon_follows(text: str, i: int) -> bool:
    """A name follows the `?`: `flag ? a : b` has its `:` at the same depth before the statement ends, `Order? next`
    does not."""
    depth = pending = 0
    prev = ""
    for m in itertools.islice(_tokens(text, i), LOOKAHEAD):
        tok = m.group(0)
        depth += (tok in OPEN) - (tok in CLOSE)
        if depth < 0 or _ends_statement(tok, depth, prev):
            return False
        if depth == 0 and tok in "?:":
            pending += {"?": 1, ":": -1}[tok]   # a `?` in between opens a ternary of its own, which takes the next `:`
            if pending < 0:
                return True
        prev = tok
    return False


def _ends_statement(tok: str, depth: int, prev: str) -> bool:
    """Where the search for a `:` stops: the end of the statement, the next argument, an assignment, a body."""
    if tok == "{":
        return depth == 1 and prev not in ("switch", "with", "new", "is", "]", ">")
    return depth == 0 and tok in (";", ",", "=")


# ---- the scan ---------------------------------------------------------------------------------------------------

class _Level:
    """One open brace: its kind, the parentheses open inside it, where its current statement starts, whether that
    statement has an `=` outside parentheses, the unit it is the body of, and `arrow` for an expression body."""
    def __init__(self, kind: str, name: str = "", unit: dict = None, arrow: bool = False, start: int = -1):
        self.kind, self.name, self.unit, self.arrow, self.start = kind, name, unit, arrow, start   # `start`: a property's head
        self.paren, self.seg, self.eq, self.arms = 0, -1, False, 0   # `arms`: a switch expression, 1 before an arm's `=>`, 2 after


class _Scan:
    def __init__(self, text: str):
        self.text, self.out, self.levels, self.units, self.prev = text, list(text), [_Level("top")], [], ""

    def run(self):
        handlers = {"(": self._open, "[": self._open, ")": self._close, "]": self._close, "{": self._brace, "}": self._unbrace,
                    ";": self._semicolon, "=": self._equals, "=>": self._arrow, "?": self._question, "foreach": self._foreach,
                    "switch": self._switch, "case": self._case, ",": self._comma}
        for m in _tokens(self.text):
            tok = m.group(0)
            top = self.levels[-1]
            if top.seg < 0:
                top.seg = m.start()
            if tok in handlers:
                handlers[tok](m.start(), top)
            self.prev = tok

    def _head(self, top: _Level, pos: int) -> str:
        return _quiet(self.text[top.seg:pos])

    def _open(self, _pos: int, top: _Level):
        top.paren += 1

    def _close(self, _pos: int, top: _Level):
        top.paren = max(top.paren - 1, 0)

    def _equals(self, _pos: int, top: _Level):
        top.eq = top.eq or top.paren == 0

    def _paths(self, more: int):
        """McCabe counts the ways through a switch, not the switch: each `case` label and each arm of a switch
        expression is one, added to the unit that holds it (the token reader counts each `switch` once)."""
        unit = next((lv.unit for lv in reversed(self.levels) if lv.unit), None)
        if unit:
            unit["paths"] += more

    def _switch(self, _pos: int, _top: _Level):
        self._paths(-1)

    def _case(self, _pos: int, _top: _Level):
        if self.prev != "goto":
            self._paths(1)

    def _comma(self, _pos: int, top: _Level):
        if top.arms and not top.paren:
            top.arms = 1

    def _foreach(self, pos: int, _top: _Level):
        self.out[pos + 3:pos + 7] = "    "

    def _question(self, pos: int, _top: _Level):
        if not _ternary(self.text, pos):
            self.out[pos] = " "

    def _semicolon(self, pos: int, top: _Level):
        if top.paren:
            return
        if top.arrow:
            self.out[pos] = "}"
            self._pop(pos)
        else:
            top.seg, top.eq = -1, False

    def _unit(self, top: _Level, name: str, where: tuple, fname: str = "", params: str = None) -> dict:
        """A unit: `where` is (where its name is in the head, counted from the head's start; the brace that opens
        it); `params` its own parameter list, none for an accessor or a property (`callable` says which it is)."""
        at, brace = where
        owner = [lv.name for lv in self.levels if lv.kind == "type"]
        unit = dict(name=".".join(owner + [name]), fname=fname or name, start=top.seg, brace=brace, end=-1, name_pos=top.seg + at,
                    declared=top.start if top.kind == "prop" else top.seg, params=params or "()", paths=0,
                    callable=params is not None, type=owner[-1] if owner else "")   # an accessor is declared where its property is
        self.units.append(unit)
        return unit

    def _pop(self, pos: int):
        """Close the innermost level at `pos`; a block ends a statement of its parent, an expression does not."""
        level = self.levels.pop() if len(self.levels) > 1 else self.levels[-1]
        if level.unit:
            level.unit["end"] = pos
        parent = self.levels[-1]
        if level.kind not in ("expr", "lambda") and parent.paren == 0:
            parent.seg, parent.eq = -1, False

    def _unbrace(self, pos: int, top: _Level):
        if top.arrow:   # an expression body that met no `;`: not a body after all
            self.out[top.unit["brace"]:top.unit["brace"] + 2] = "=>"
            self.units.remove(top.unit)
            self.levels.pop()
            top = self.levels[-1]
        if top.kind == "expr":
            self.out[pos] = ")"
        self._pop(pos)

    def _arrow(self, pos: int, top: _Level):
        """`=>` after a member's head, an accessor or a local function's head opens an expression body."""
        if top.arms == 1 and not top.paren:
            top.arms = 2   # a later `=>` in the same arm is a lambda, the arm's value
            self._paths(1)
        if top.paren or top.eq or top.kind in ("expr", "enum"):
            return
        head = self._head(top, pos)
        named = self._arrow_name(top, head)
        if named:
            self.out[pos:pos + 2] = "{ "
            self.levels.append(_Level("body", unit=self._unit(top, named[0], (named[1], pos), *named[2:]), arrow=True))

    def _arrow_name(self, top: _Level, head: str):
        """(name, index, name to judge) of the unit an expression body belongs to, None for a lambda."""
        if top.kind == "prop":
            m = ACCESSOR.search(head)
            return (f"{top.name}.{m.group(1)}", m.start(1), top.name) if m else None
        found = callable_head(head) if top.kind == "type" else _local_function(head)
        if found:
            return found[0], found[1], found[0], found[3]
        name, at = _member_name(head)
        return (name, at, "") if top.kind == "type" and name else None

    def _brace(self, pos: int, top: _Level):
        inside = top.paren or top.kind in ("expr", "enum")   # only a lambda can open here: its `=>` is just before the brace
        head = _quiet(self.text[max(top.seg, pos - TAIL):pos]) if inside else self._head(top, pos)
        level = self._lambda_or_expression(top, head) or self._declaration(top, head, pos) or self._in_body(top, head, pos)
        if level.kind == "expr":
            self.out[pos], level.arms = "(", int(bool(SWITCH.search(head)))
        self.levels.append(level)

    def _lambda_or_expression(self, top: _Level, head: str):
        if head.endswith("=>") or DELEGATE.search(head):
            return _Level("lambda")
        if top.paren or top.kind in ("expr", "enum"):
            return _Level("expr")
        return None

    def _declaration(self, top: _Level, head: str, pos: int):
        """The level a brace opens in a namespace, a type or a property, None inside a body."""
        if top.kind == "prop":
            m = ACCESSOR.search(head)
            return _Level("body", unit=self._unit(top, f"{top.name}.{m.group(1)}", (m.start(1), pos), top.name)) if m else _Level("expr")
        if top.kind not in ("top", "ns", "type"):
            return None
        decl = TYPE_DECL.match(head)
        if decl:
            kind = {"namespace": "ns", "enum": "enum"}.get(decl.group(1), "type")
            return _Level(kind, name=decl.group(2).split(".")[-1])
        return self._member(top, head, pos) if top.kind == "type" else None

    def _member(self, top: _Level, head: str, pos: int) -> _Level:
        if top.eq:
            return _Level("expr")   # `Order first = new Order { Total = 1 };`
        found = callable_head(head)
        if found:
            return _Level("body", unit=self._unit(top, found[0], (found[1], pos), params=found[3]))
        return _Level("prop", name=_member_name(head)[0], start=top.seg)

    def _in_body(self, top: _Level, head: str, pos: int) -> _Level:
        found = _local_function(head)
        if found:
            return _Level("body", unit=self._unit(top, found[0], (found[1], pos), params=found[3]))
        return _Level(_statement_brace(head))


def units(text: str) -> tuple:
    """(shaped text, units): each unit a dict with `name` (`Type.Member`), `fname` (the name to judge), `start` (its
    head), `brace` and `end` (its body), `name_pos` and `params` (its own parameter list), sorted by position; a unit never closed is left out."""
    scan = _Scan(mask(text))
    scan.run()
    return "".join(scan.out), [u for u in scan.units if u["end"] > u["brace"]]


def finish(fx: dict, unit: dict, shaped: str) -> dict:
    """What C# says about a measured unit that the shared reader cannot know: its qualified name, the line of its
    name, whether other code may call it, whether a test attribute marks it."""
    head, own = shaped[unit["declared"]:unit["brace"]], shaped[unit["start"]:unit["brace"]]
    above = shaped[shaped.rfind("\n", 0, max(shaped.rfind("\n", 0, unit["declared"]), 0)) + 1:unit["declared"]]
    fx.update(name=unit["name"], fname=unit["fname"], cyclomatic=fx["cyclomatic"] + unit["paths"], line=shaped.count("\n", 0, unit["name_pos"]) + 1,
              public=bool(VISIBLE.search(head)) and not re.search(r"\bprivate\b", own), test=fx["test"] or bool(TEST_ATTRIBUTE.search(head)),
              docstring=fx["docstring"] or "//" in above or "*/" in above)
    return fx
