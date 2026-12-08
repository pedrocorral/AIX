"""Leaf: the readability numbers of one function. Cyclomatic (McCabe) and cognitive (SonarSource) complexity,
nesting depth, parameter count, single-letter names and magic numbers, for Python by AST and for JS/TS, Rust and
Java by tokens and braces; plus the targets (`dir`, `file`, `file:func`) and the per-file function list."""
import ast, re
from pathlib import Path

from codefiles import CODE_ROOTS, ROOT, EXT, STYLE_EXT, rel, source_files
from tokenwalk import CSHARP_RX, TOKEN_RX, _TokenWalk
import csharpunits
from heads import FUNC_HEAD, blank_children, brace_block, children_of, context_label, head_body, js_units, lines_before
from depedges import iter_functions
import hygiene
from passthrough import _param_names, dictated, passthrough_py, passthrough_tokens


DEFAULTS = dict(max_lines=60, max_cognitive=15, max_cyclomatic=10, max_nesting=4, max_params=5, max_file_lines=400)
PLAIN_NUMBERS = {0, 1, 2, -1, 10, 100, 1000, 0.5, 1.0, 0.0, 2.0} | {200, 201, 202, 204, 301, 302, 304, 400, 401, 403, 404, 405, 409, 410, 422, 429, 500, 502, 503, 504}
TEST_LINES_FACTOR = 2      # a test is a sequential story: twice the line limit, no magic-number or docstring advice
JSX = re.compile(r"</|/>")
LOOP_VARS = {"i", "j", "k", "n", "x", "y", "z", "_", "e", "f", "p", "m", "t"}
CASE = {"python": ("snake", re.compile(r"^_{0,2}[a-z][a-z0-9_]*$")), "rust": ("snake", re.compile(r"^[a-z][a-z0-9_]*$")),
        "js": ("camel", re.compile(r"^[a-z$_][A-Za-z0-9$_]*$")), "java": ("camel", re.compile(r"^[a-z][A-Za-z0-9]*$")),
        "abap": ("snake", re.compile(r"^[a-z0-9_~/]+$")),
        "csharp": ("pascal", re.compile(r"^(?:[A-Z][A-Za-z0-9_]*|operator .*|~\w+|this)$"))}   # ABAP names are case-insensitive: read in lower case, never a finding


def thresholds():
    """.aix/config.yaml `style:` block overrides DEFAULTS; missing keys keep the default."""
    out = dict(DEFAULTS)
    fy = ROOT / ".aix" / "config.yaml"
    if fy.exists():
        block = re.search(r"^style:\s*\n((?:[ \t]+\S.*\n?)+)", fy.read_text(encoding="utf-8"), re.M)
        if block:
            for k, v in re.findall(r"^\s+(\w+):\s*([\d.]+)", block.group(1), re.M):
                if k in out:
                    out[k] = float(v) if "." in v else int(v)
    return out


# ---- Python metrics -------------------------------------------------------------------------------------------

BRANCH = (ast.If, ast.For, ast.While, ast.AsyncFor, ast.ExceptHandler, ast.IfExp, ast.With, ast.AsyncWith, ast.Try)
NESTING = (ast.If, ast.For, ast.While, ast.AsyncFor, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.Try, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


BRANCH_NODES = (ast.If, ast.For, ast.While, ast.AsyncFor, ast.ExceptHandler, ast.IfExp)


def _branches(node) -> int:
    """How many decision points one node adds to McCabe's count."""
    if isinstance(node, BRANCH_NODES):
        return 1
    if isinstance(node, ast.BoolOp):
        return len(node.values) - 1
    if isinstance(node, ast.comprehension):
        return 1 + len(node.ifs)
    return len(node.cases) if isinstance(node, ast.Match) else 0


def cyclomatic_py(fn) -> int:
    return 1 + sum(_branches(node) for node in ast.walk(fn))


class _Cognitive:
    """SonarSource cognitive complexity walk: +1 per break in linear flow, +nesting for the nested ones,
    elif/else without nesting penalty, +1 per boolean-operator sequence and per recursion."""
    def __init__(self, fn):
        self.fn, self.total, self.items = fn, 0, []

    def add(self, node, inc, reason):
        self.total += inc; self.items.append((getattr(node, "lineno", self.fn.lineno), inc, reason))

    def visit(self, node, depth):
        """Dispatch one node and visit what the handler hands back; the handlers never call visit themselves."""
        for child, d in self._handle(node, depth):
            self.visit(child, d)

    def _handle(self, node, depth) -> list:
        """(child, depth) pairs still to visit after this node's own cost is added."""
        handler = self._handler(node)
        if handler:
            return handler(node, depth)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and node is not self.fn:
            return _at(ast.iter_child_nodes(node), depth + 1)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == self.fn.name:
            self.add(node, 1, "recursion (+1)")
        return _at(ast.iter_child_nodes(node), depth)

    def _handler(self, node):
        if isinstance(node, ast.If):
            return self._if
        if isinstance(node, (ast.For, ast.While, ast.AsyncFor)):
            return self._loop
        return {ast.Try: self._try, ast.IfExp: self._ternary, ast.BoolOp: self._bool, ast.ListComp: self._comprehension, ast.SetComp: self._comprehension,
                ast.DictComp: self._comprehension, ast.GeneratorExp: self._comprehension}.get(type(node))

    def _comprehension(self, node, depth) -> list:
        """A comprehension is a loop: +1 and the nesting level, +1 per further `for`, +1 per `if` clause; what it
        holds is one level deeper (sonar-python; complexipy agrees, benchmark section 16)."""
        self.add(node, 1 + depth, f"comprehension (+1, nesting +{depth})" if depth else "comprehension (+1)")
        for extra in node.generators[1:]:
            self.add(extra.iter, 1, "comprehension for (+1)")
        for cond in [c for g in node.generators for c in g.ifs]:
            self.add(cond, 1, "comprehension if (+1)")
        return _at(ast.iter_child_nodes(node), depth + 1)

    def _ternary(self, node, depth) -> list:
        self.add(node, 1 + depth, "ternary (+1)")
        return _at(ast.iter_child_nodes(node), depth + 1)

    def _bool(self, node, depth) -> list:
        self.add(node, 1, "boolean operator sequence (+1)")
        return _at(node.values, depth)

    def _if(self, node, depth, is_elif=False) -> list:
        if not is_elif:
            self.add(node, 1 + depth, f"if (+1, nesting +{depth})" if depth else "if (+1)")
        out = _at(node.body, depth + 1) + [(node.test, depth)]
        if not node.orelse:
            return out
        if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If) and node.orelse[0].col_offset == node.col_offset:   # `elif`, not `else: if` (indented deeper)
            self.add(node.orelse[0], 1, "elif (+1)")
            return out + self._if(node.orelse[0], depth, is_elif=True)
        self.add(node.orelse[0], 1, "else (+1)")
        return out + _at(node.orelse, depth + 1)

    def _loop(self, node, depth) -> list:
        self.add(node, 1 + depth, f"loop (+1, nesting +{depth})" if depth else "loop (+1)")
        return _at(node.body + node.orelse, depth + 1)

    def _try(self, node, depth) -> list:
        out = _at(node.body + node.orelse + node.finalbody, depth)
        for h in node.handlers:
            self.add(h, 1 + depth, f"except (+1, nesting +{depth})" if depth else "except (+1)")
            out += _at(h.body, depth + 1)
        return out


def _at(nodes, depth) -> list:
    return [(n, depth) for n in nodes]


def cognitive_py(fn):
    """SonarSource cognitive complexity: +1 per break in linear flow (if/elif/else, loops, comprehensions, except,
    ternary, boolean-operator sequences, recursion), +nesting level for the nested ones, elif/else without nesting penalty.
    Returns (total, [(line, increment, reason)])."""
    c = _Cognitive(fn)
    for stmt in fn.body:
        c.visit(stmt, 0)
    return c.total, c.items


def nesting_py(fn):
    """(max depth, (first line, last line) of the deepest block) — the block to extract."""
    best = (0, (fn.lineno, fn.lineno))

    def visit(node, depth):
        nonlocal best
        if isinstance(node, NESTING) and node is not fn:
            depth += 1
            if depth > best[0]:
                best = (depth, (node.lineno, getattr(node, "end_lineno", node.lineno)))
        for child in ast.iter_child_nodes(node):
            visit(child, depth)
    visit(fn, 0)
    return best


def _loop_names(fn) -> set:
    out = set()
    for node in ast.walk(fn):
        if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            out |= {n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)}
    return out


def names_py(fn):
    """Single-letter names assigned outside loops/comprehensions (loop counters are fine)."""
    skip = _loop_names(fn) | {"_"}
    stores = (n for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
    return sorted({(n.lineno, n.id) for n in stores if len(n.id) == 1 and n.id not in skip})


def magic_py(fn):
    out = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool) and node.value not in PLAIN_NUMBERS:
            out.append((node.lineno, node.value))
    return sorted(set(out))


def is_test(file: Path, name: str) -> bool:
    p = file.resolve()
    return "tests" in p.parts or "test" in p.parts or "__tests__" in p.parts or p.name.startswith("test_") \
        or p.name.endswith(("_test.py", ".test.ts", ".test.tsx", ".test.js", ".spec.ts", ".spec.js", ".testclasses.abap", "Tests.cs", "Test.cs")) or name.startswith("test") \
        or (p.suffix == ".cs" and any(part.endswith(("Tests", "Test")) for part in p.parts[:-1]))   # the project folder `Shop.Tests/`


def analyse_py(file: Path, cls, fn, lang="python", lines: list = None):
    params = [a.arg for a in fn.args.args + fn.args.kwonlyargs if a.arg not in ("self", "cls")]
    cog, cog_items = cognitive_py(fn)
    depth, block = nesting_py(fn)
    doc = ast.get_docstring(fn) is not None
    return dict(name=f"{cls + '.' if cls else ''}{fn.name}", file=rel(file), line=fn.lineno, lang=lang,
                lines=(fn.end_lineno or fn.lineno) - fn.lineno + 1, params=len(params), cyclomatic=cyclomatic_py(fn),
                cognitive=cog, cognitive_items=cog_items, nesting=depth, deepest=block, docstring=doc, passthrough=passthrough_py(fn), hygiene=hygiene.function_py(fn, lines or [], cls, is_test(file, fn.name)),
                public=not fn.name.startswith("_"), short_names=names_py(fn), magic=magic_py(fn), fname=fn.name, node=fn, cls=cls,
                test=is_test(file, fn.name), decorated=bool(fn.decorator_list), jsx=False)


# ---- other languages: tokens and braces --------------------------------------------------------------------------

def _params_of(head: str, name: str = "") -> int:
    """Parameters of the head, however many lines it spans: the list after the name, generics and annotation
    arguments removed so that their commas do not count."""
    m = (re.search(rf"\b{re.escape(name)}\b[^(]*\(((?:[^()]|\([^()]*\))*)\)", head) if name else None) or re.search(r"\(((?:[^()]|\([^()]*\))*)\)", head)
    inner = m.group(1) if m else ""
    for _ in range(3):
        inner = re.sub(r"\[[^\[\]]*\]", "_", re.sub(r"<[^<>]*>|\([^()]*\)", "", inner))   # `[a, b]` is one pattern, `[FromBody, Required] T x` one parameter
    return len([p for p in inner.split(",") if p.strip() and p.strip() not in ("self", "&self", "&mut self", "this")])


def _advice_tokens(cleaned: str, start_line: int):
    """(magic numbers, single-letter names) with their lines."""
    magic = sorted({(start_line + cleaned.count("\n", 0, m.start()), float(m.group(0))) for m in re.finditer(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", cleaned)
                    if float(m.group(0)) not in PLAIN_NUMBERS})
    short = sorted({(start_line + cleaned.count("\n", 0, m.start()), m.group(1)) for m in re.finditer(r"\b(?:let|const|var|mut)\s+([a-zA-Z])\b", cleaned) if m.group(1) not in LOOP_VARS})
    return magic, short


TOKENS = {"csharp": CSHARP_RX}


def analyse_tokens(file: Path, name: str, span: tuple, text: str, lang: str):
    """One brace-language function: `span` is (start of the head, position of the body's brace, children), the
    children being the (brace, end) spans of the functions inside it, measured on their own and blanked out of
    this one's code."""
    head_start, header_end, children = span
    while head_start < header_end and text[head_start] in " \t\r\n":
        head_start += 1   # a Rust head match may begin on the blank line above the `fn`
    start_line = text.count("\n", 0, header_end) + 1
    body = brace_block(text, header_end, lang)
    own = blank_children(body, header_end, children)
    head = text[head_start:text.find("{", header_end)]   # the whole head: a parameter list may span lines
    cleaned = re.sub(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`", " ", own, flags=re.S)
    if lang == "rust":
        cleaned = re.sub(r"\bif\b(?=[^{};\n]*=>)", "  ", cleaned)   # a match arm's guard (`Short(ch) if ch == 'h' =>`) is part of the arm, not a branch
    walk = _TokenWalk(start_line, lang)
    for m in TOKENS.get(lang, TOKEN_RX).finditer(cleaned):
        walk.feed(m.group(0), start_line + cleaned.count("\n", 0, m.start()))
    before = lines_before(text, head_start, header_end, lang)
    magic, short = _advice_tokens(cleaned, start_line)
    decorated = bool(re.search(r"@\w+\s*(?:\([^)]*\))?\s*|^\s*#\[", before, re.M)) or dictated(text, head, header_end, lang)
    forwards = passthrough_tokens(re.sub(r"//[^\n]*|/\*.*?\*/", " ", body, flags=re.S), head, name, lang, decorated)
    lines = body.count("\n") + 1 - sum(text.count("\n", cb, ce) for cb, ce in children)
    fx = dict(name=name, file=rel(file), line=start_line, head_line=text.count("\n", 0, head_start) + 1, lang=lang, lines=lines, params=_params_of(head, name), cyclomatic=walk.cyc,
              cognitive=walk.cog, cognitive_items=walk.items, nesting=max(walk.depth - 1, 0), deepest=(walk.deepest_line, walk.deepest_line),
              docstring=any(x in before for x in ("///", "/**", "*/", "//")), public=not name.startswith("_"), short_names=short, magic=magic, fname=name, src=body, own=own,
              test=is_test(file, name), decorated=decorated, passthrough=forwards, jsx=bool(JSX.search(body)) or file.suffix in (".jsx", ".tsx"))
    fx["src_head"] = head
    fx["hygiene"] = hygiene.function_tokens(fx, _param_names(head, name, lang))
    return fx


# ---- targets ----------------------------------------------------------------------------------------------------

def resolve_file(spec: str):
    p = ROOT / spec if not Path(spec).is_absolute() else Path(spec)
    if p.is_file():
        return p
    for e in STYLE_EXT:
        if p.with_suffix(e).is_file():
            return p.with_suffix(e)
    return None


def _func_target(spec: str, sep: str):
    if sep not in spec:
        return None
    path, name = spec.rsplit(sep, 1)
    f = resolve_file(path)
    return ("func", f, name) if f and name else None


def parse_target(spec: str):
    """-> ('dir', Path) | ('file', Path) | ('func', Path, name) | None. Accepts path:func, path::Class.m, path/func."""
    for sep in ("::", ":"):  # explicit function separators first: "a.py::m" must not be read as a file
        t = _func_target(spec, sep)
        if t:
            return t
    p = ROOT / spec if not Path(spec).is_absolute() else Path(spec)
    if p.is_dir():
        return ("dir", p)
    f = resolve_file(spec)
    if f:
        return ("file", f)
    return _func_target(spec, "/")


def _python_functions(file: Path, text: str) -> list:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    return [analyse_py(file, cls, fn, lines=text.splitlines()) for cls, fn in iter_functions(tree)]


def _token_functions(file: Path, text: str, lang: str) -> list:
    if lang == "js":
        return _js_functions(file, text)
    out = []
    for m in FUNC_HEAD[lang].finditer(text):
        hb = head_body(text, m, lang)   # None: a keyword, a signature, a call, a declaration
        if hb:
            out.append(analyse_tokens(file, hb[0], (m.start(), hb[1], ()), text, lang))
    return out


def _js_functions(file: Path, text: str) -> list:
    """Every JS/TS function with a block body is a unit, a callback included, each measured on its own code; an
    anonymous one is named by what it is passed to (`app.get('/users') callback`) and its line."""
    units = js_units(text)
    children = children_of(units)
    out = []
    for name, start, brace, end in units:
        label = name or f"{context_label(text, start)} (l.{text.count(chr(10), 0, brace) + 1})"
        fx = analyse_tokens(file, label, (start, brace, children[brace]), text, "js")
        fx["anonymous"] = name is None
        out.append(fx)
    return out


def _csharp_functions(file: Path, text: str) -> list:
    """C# units come from csharpunits, on its shaped text: every brace left is a block, every `?` a ternary."""
    shaped, units = csharpunits.units(text)
    children = children_of([(u["name"], u["start"], u["brace"], u["end"]) for u in units])
    fxs = [csharpunits.finish(analyse_tokens(file, u["fname"], (u["start"], u["brace"], children[u["brace"]]), shaped, "csharp"), u, shaped) for u in units]
    return [dict(fx, params=_params_of(u["params"])) for fx, u in zip(fxs, units)]   # its own list: an attribute's parentheses are not parameters


def functions_in(file: Path):
    lang = STYLE_EXT.get(file.suffix)
    if not lang or file.name.endswith(".d.ts"):   # type declarations have no bodies
        return []
    text = file.read_text(encoding="utf-8", errors="replace")
    if lang == "abap":
        import abapstyle
        return abapstyle.functions(file, text, PLAIN_NUMBERS)
    if lang == "csharp":
        return _csharp_functions(file, text)
    return _python_functions(file, text) if lang == "python" else _token_functions(file, text, lang)


_REEXPORT_INDEX = None


def _from_imports(f: Path) -> list:
    """(module, names) of every `from m import a, b` in a file, parenthesised multi-line imports included."""
    text = f.read_text(encoding="utf-8", errors="replace")
    return [(m.group(1), m.group(2) or m.group(3)) for m in re.finditer(r"^\s*from\s+([\w.]+)\s+import\s+(?:\(([^)]*)\)|([^\n]+))", text, re.M | re.S)]


def reexported_from(file: Path) -> set:
    """Names other Python files of the project import from this module (`from .compat import urlparse`): a
    compatibility module re-exports on purpose. Built once per run over the code roots."""
    global _REEXPORT_INDEX
    if _REEXPORT_INDEX is None:
        _REEXPORT_INDEX = {}
        for f in source_files(CODE_ROOTS):
            if f.suffix == ".py":
                for mod, names in _from_imports(f):
                    _REEXPORT_INDEX.setdefault(mod.split(".")[-1], set()).update(n.strip().split(" as ")[0] for n in names.split(","))
    return _REEXPORT_INDEX.get(file.stem, set())


def file_hygiene(file: Path) -> list:
    """(line, message) for the file-level leftovers: imports nothing in the file uses."""
    lang = EXT.get(file.suffix)
    text = file.read_text(encoding="utf-8", errors="replace")
    if lang == "python":
        try:
            return hygiene.unused_imports_py(ast.parse(text), text, file.name, reexported_from(file))
        except SyntaxError:
            return []
    return hygiene.unused_imports_tokens(text, lang, file.name) if lang else []


def file_lines(file: Path) -> int:
    return file.read_text(encoding="utf-8", errors="replace").count("\n") + 1
