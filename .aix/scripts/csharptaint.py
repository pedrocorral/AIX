"""Leaf: taint analysis of C# files without a parser, the JS walk (jstaint._Walk) with C# rules, as javataint does
for Java. Statement by statement, scoped by braces: request input flows through assignments, `+`, interpolated
strings and `string.Format`; a sink reached without a sanitiser is a finding; a method called with tainted
arguments is followed two calls deep, in this file or by name and arity in another.

Input is: the parameters of an action (a public method of a controller, a Razor page model or a hub; any parameter
with `[FromQuery]`, `[FromBody]`, `[FromRoute]`, `[FromForm]`, `[FromHeader]`), the parameters of a minimal API
handler (`app.MapGet("/x", (string id) => ...)`), and `Request.Query[...]`, `.Form`, `.Headers`, `.Cookies`,
`.Path`, `.QueryString`, `.Body`, `RouteData.Values[...]`. A parameter the container injects (an interface, a
logger, a context, a `CancellationToken`) is not input.

Evidence to review, not proof: no types, no filters, no model validation. A redirect to a target the lines above
gave to `Url.IsLocalUrl` (or to IdentityServer's `GetAuthorizationContextAsync`) is checked and not reported."""
import re
from pathlib import Path

from codefiles import ROOT, rel, source_files
from jstaint import Rules, _Walk, body_statements, method_index, strip_comments
from securityrules import SKIP_FILE, MARKER_LINES

SOURCES = re.compile(r"\b(?:Request|HttpContext\.Request|context\.Request|httpContext\.Request)\.(?:Query|Form|Headers|Cookies|Params|QueryString|Path|PathBase|Body|RouteValues|ReadFormAsync|ReadFromJsonAsync)\b"
                     r"|\bRequest\[|\bRouteData\.Values\b")
BINDING = re.compile(r"\[\s*From(?:Query|Body|Route|Form|Header)\b")
INJECTED = re.compile(r"^(?:I[A-Z]\w*|\w*(?:Logger|Context|Service|Services|Manager|Repository|Factory|Provider|Client|Mediator|Options|Token|Accessor|Environment|Configuration)\w*)(?:<.*>)?\??$")
CONTROLLER = re.compile(r":\s*[^{;]*\b(?:Controller|ControllerBase|PageModel|Hub|ODataController|ApiController)\b|\[\s*ApiController\b")
MINIMAL = re.compile(r"\.Map(?:Get|Post|Put|Delete|Patch|Methods)?\(\s*[^,()]+,\s*(?:async\s*)?\(((?:[^()]|\([^()]*\))*)\)\s*=>")
G = r"(?:<[^<>()]*>)?"   # the generic arguments of a call
SINKS = [  # (call head, VUL row, CWE, kind, which argument is dangerous)
    (rf"\b(?:ExecuteSqlRaw(?:Async)?|FromSqlRaw|SqlQueryRaw|SqlQuery|ExecuteSqlCommand(?:Async)?){G}\(|\bnew\s+\w*(?:Command|DataAdapter)\(", "VUL-INJ-001", "CWE-89", "SQL statement", "first"),
    (rf"\.(?:Query|Execute|ExecuteScalar|ExecuteReader|QueryFirst|QuerySingle|QueryMultiple)\w*{G}\(", "VUL-INJ-001", "CWE-89", "SQL statement", "first-assembled"),
    (r"\bProcess\.Start\(|\bnew\s+ProcessStartInfo\(", "VUL-INJ-002", "CWE-78", "shell command", "any"),
    (r"\bFile\.(?:Open|Read|Write|Append|Create|Delete|Copy|Move|Replace)\w*\(|\bnew\s+(?:FileStream|StreamReader|StreamWriter|FileInfo|DirectoryInfo)\(|\bPhysicalFile\(|\bDirectory\.(?:Delete|GetFiles|EnumerateFiles|CreateDirectory)\(",
     "VUL-INJ-002", "CWE-22", "file path", "first"),
    (r"(?<![\w.])Redirect(?:Permanent)?\(|\bResponse\.Redirect\(|\bnew\s+RedirectResult\(", "VUL-WEB-003", "CWE-601", "redirect target", "first"),
    (r"\b\w*[fF]ormatter\w*\.(?:Deserialize|UnsafeDeserialize)\(|\bnew\s+(?:BinaryFormatter|LosFormatter|SoapFormatter|NetDataContractSerializer)\(\)\.Deserialize\(", "VUL-INPUT-002", "CWE-502", "deserialisation", "any"),
    (r"\.(?:GetAsync|GetStringAsync|GetStreamAsync|GetByteArrayAsync|PostAsync|PutAsync|DownloadString|DownloadData|OpenRead)\(|\bWebRequest\.Create(?:Http)?\(|\bnew\s+HttpRequestMessage\(", "VUL-INPUT-001", "CWE-918", "outbound request URL", "first"),
    (r"\bHtml\.Raw\(|\bnew\s+(?:HtmlString|MarkupString)\(|\bResponse\.Write(?:Async)?\(", "VUL-WEB-001", "CWE-79", "HTML response", "any"),
    (r"\bType\.GetType\(|\bActivator\.CreateInstance\(|\bAssembly\.Load(?:From|File)?\(", "VUL-INJ-002", "CWE-470", "type loading", "first"),
    (r"\bnew\s+DirectorySearcher\(", "VUL-INJ-001", "CWE-90", "LDAP query", "assembled"),
    (r"\.Select(?:Nodes|SingleNode)\(|\bXPath(?:SelectElements?|Evaluate)\(|\bXPathExpression\.Compile\(", "VUL-INJ-001", "CWE-643", "XPath query", "assembled"),
]
ASSIGN_SINKS = [(r"\.CommandText\s*=(?!=)", "VUL-INJ-001", "CWE-89", "SQL statement"),
                (r"\.(?:FileName|Arguments)\s*=(?!=)", "VUL-INJ-002", "CWE-78", "shell command"),
                (r"\.Filter\s*=(?!=)", "VUL-INJ-001", "CWE-90", "LDAP query")]
ASSIGN = re.compile(r"^\s*(?:(?:await\s+)?using\s+)?((?:var|[\w.]+(?:<[^=]*?>)?(?:\[\])*\??)\s+)?(\w+)\s*(\+?=)(?![=>])\s*(.+?);?\s*$", re.S)   # `var q = ...;`, `q = ...;`, `q += ...;`
LOOP = re.compile(r"\bforeach\s*\(\s*(?:var|[\w.<>\[\]?]+)\s+(\w+)\s+in\s+(.+?)\)")
CALL = r"\((?:[^()]|\([^()]*\))*\)"
SANITISED = re.compile(rf"\b(?:int|long|short|byte|decimal|double|float|bool|Guid|DateTime|DateTimeOffset|Enum|Int32|Int64)\.(?:Parse|ParseExact|TryParse){G}{CALL}|\bConvert\.To\w+{CALL}"
                       rf"|\b(?:HtmlEncoder\.Default|JavaScriptEncoder\.Default|UrlEncoder\.Default|WebUtility|HttpUtility|Uri|Regex|Path)\.(?:Encode|HtmlEncode|UrlEncode|HtmlAttributeEncode|EscapeDataString|Escape|GetFileName|GetFileNameWithoutExtension){CALL}")
METHOD = re.compile(r"(?:^|\n)[ \t]*(?:\[[^\]\n]*\][ \t]*)*((?:(?:public|private|protected|internal|static|async|virtual|override|sealed|new|unsafe|partial)\s+)*)[\w.<>\[\],? ]+?\s+(\w+)\s*(?:<[^<>()]*>)?\s*"
                    r"\(((?:[^()]|\([^()]*\))*)\)\s*(?:where\b[^{;]*)?\{")
NOT_METHODS = {"if", "for", "foreach", "while", "switch", "catch", "using", "lock", "fixed", "return", "new", "when"}
HOLE = re.compile(r"\{([^{}:]+)(?::[^{}]*)?\}")
INTERPOLATED = re.compile(r"\$@?\"((?:[^\"\\]|\\.)*)\"|@\$\"((?:[^\"]|\"\")*)\"")
INITIALISER = re.compile(r"=\s*new\b[^;{}]*\{")
LONGEST = 40   # lines one statement may take
TARGET = re.compile(r"\bRedirect(?:Permanent)?\(\s*([\w.]+)\s*\)")
CHECKS = r"\b(?:IsLocalUrl|GetAuthorizationContextAsync|IsValidReturnUrl)\(\s*"
LOOK_BACK = 60   # lines above a redirect where its check is looked for
STANDS_ALONE = ("[", "//", "*", "/*", "#")   # an attribute, a comment or a directive is a statement of its own


def expose_holes(line: str) -> str:
    """`$"WHERE id = '{id}'"` -> `"" + (id) + ""`: what an interpolated string computes, written as the walk reads it."""
    def as_sum(m) -> str:
        holes = HOLE.findall((m.group(1) or m.group(2) or "").replace("{{", "").replace("}}", ""))
        return '""' + "".join(f" + ({h})" for h in holes) + ' + ""' if holes else '""'
    return INTERPOLATED.sub(as_sum, line)


def cs_statements(lines: list, first: int = 1) -> list:
    """(line number, text) per statement: it runs until `;`, `{` or `}` closes it; an object initialiser
    (`var order = new Order { Name = model.Name, ... };`) is one statement to its `;`. At most LONGEST lines."""
    out, i = [], 0
    while i < len(lines):
        text, j = expose_holes(lines[i]), i
        while not _closed(text) and j + 1 < len(lines) and j - i < LONGEST:
            j += 1
            text += "\n" + expose_holes(lines[j])
        out.append((first + i, text))
        i = j + 1
    return out


def _closed(text: str) -> bool:
    code = strip_comments(text).rstrip()
    if not code.strip() or text.strip().startswith(STANDS_ALONE):
        return True
    if INITIALISER.search(code):
        return code.endswith(";") and code.count("{") == code.count("}")
    return code.endswith((";", "{", "}"))


def _parameters(params: str) -> list:
    """(type, name, attributes) per parameter: commas inside generics, tuples and attribute arguments do not split."""
    out, depth, chunk = [], 0, ""
    for ch in params + ",":
        if ch == "," and depth == 0:
            attributes = " ".join(re.findall(r"\[[^\]]*\]", chunk))
            words = re.sub(r"\[[^\]]*\]|=.*$", "", chunk, flags=re.S).split()
            if len(words) >= 2:
                out.append((words[-2], words[-1].lstrip("@"), attributes))
            chunk = ""
        else:
            depth += ch in "<(["
            depth -= ch in ">)]"
            chunk += ch
    return out


def parse_assign(m) -> tuple:
    """(declared, names, expr): `var q = x` declares; `q += x` is `q + (x)`, assembled and never a declaration."""
    name, op, expr = m.group(2), m.group(3), m.group(4)
    return bool(m.group(1)), [name], (f"{name} + ({expr})" if op == "+=" else expr)


def _assembled(expr: str, clean: str) -> bool:
    return "+" in clean or bool(re.search(r"\b(?:string\.Format|String\.Format|string\.Concat|string\.Join|StringBuilder|\.Append|\.AppendFormat|\.Replace)\b", clean))


def _head_sources(text: str, controller: bool) -> dict:
    """{parameter: what makes it input} for a statement that opens an action or a minimal API handler."""
    minimal = MINIMAL.search(text)
    if minimal:
        return {name: "a minimal API parameter" for kind, name, _a in _parameters(minimal.group(1)) if not INJECTED.match(kind)}
    head = METHOD.search("\n" + text)
    return _method_sources(head, controller) if head and head.group(2) not in NOT_METHODS else {}


def _method_sources(head, controller: bool) -> dict:
    """The parameters a binding attribute marks; without one, every posted parameter of a public method of a controller."""
    parameters, modifiers = _parameters(head.group(3)), head.group(1).split()
    bound = {name: BINDING.search(attributes).group(0) + "]" for _k, name, attributes in parameters if BINDING.search(attributes)}
    if bound or not controller or "public" not in modifiers or "static" in modifiers:
        return bound
    return {name: "an action parameter" for kind, name, attributes in parameters if _posted(kind, attributes)}


def _posted(kind: str, attributes: str) -> bool:
    """A parameter of an action the request fills: not one the container injects."""
    return not INJECTED.match(kind) and "FromServices" not in attributes


def rules_for(text: str) -> Rules:
    """The C# rules for one file: its public methods take input when the file declares a controller."""
    controller = bool(CONTROLLER.search(text))
    return Rules(dict(sources=SOURCES, sinks=SINKS, assign_sinks=ASSIGN_SINKS, assign=ASSIGN, loop=LOOP, sanitised=SANITISED,
                      head_sources=lambda statement: _head_sources(statement, controller), assembled=_assembled, parse_assign=parse_assign))


def _methods(text: str, lines: list) -> dict:
    """name -> (parameter names, statements of the body) for the methods of a file with a block body."""
    return {m.group(2): ([name for _k, name, _a in _parameters(m.group(3))], body_statements(text, lines, m.end() - 1, cs_statements))
            for m in METHOD.finditer(text) if m.group(2) not in NOT_METHODS}


def _load(file: Path):
    """(text, lines) of a C# file, or None when a marker skips it."""
    text = file.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    return None if any(SKIP_FILE.search(l) for l in lines[:MARKER_LINES]) else (text, lines)


def taint_file(file: Path, loaded: tuple, findings: list, index: dict, walked: dict):
    text, lines = loaded
    walk = _Walk(file, lines, _methods(text, lines), findings, rules=rules_for(text))
    walk.index, walk.walked = index, walked
    walk.run(cs_statements(lines))


def _checked_redirect(fx: tuple, lines: list) -> bool:
    """A redirect whose target the lines above gave to a return-url check."""
    target = TARGET.search(lines[fx[4] - 1]) if fx[1] == "CWE-601" and 0 < fx[4] <= len(lines) else None
    above = "\n".join(lines[max(0, fx[4] - 1 - LOOK_BACK):fx[4] - 1])
    return bool(target and re.search(CHECKS + re.escape(target.group(1)) + r"\s*[,)]", above))


def taint(paths) -> list:
    """Findings for every C# file under `paths`, deduplicated by (row, file, line); calls into other files of the
    same paths are followed two levels deep, by name and arity."""
    files = _files(paths)
    index, walked, findings = method_index(files, _methods), {}, []
    for f, loaded in files.items():
        taint_file(f, loaded, findings, index, walked)
    lines_of = {rel(f): loaded[1] for f, loaded in files.items()}
    unique = {(fx[0], fx[3], fx[4]): fx for fx in reversed(findings)}   # the first of each (row, file, line)
    return [fx for fx in findings if unique[fx[0], fx[3], fx[4]] is fx and not _checked_redirect(fx, lines_of.get(fx[3], []))]


def _files(paths) -> dict:
    """{file: (text, lines)} of the C# files below the paths that no marker skips."""
    files = {}
    for p in paths:
        base = (ROOT / p) if not Path(p).is_absolute() else Path(p)
        for f in ([base] if base.is_file() else source_files([str(base)])):
            loaded = _load(f) if f.suffix == ".cs" else None
            if loaded is not None:
                files[f] = loaded
    return files
