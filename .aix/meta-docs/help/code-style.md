aix code style [TARGET...] [--all] [--gate] [--report] [--selftest]

READABILITY, per function, with specific feedback. TARGET is a folder, a file (extension optional), or one
function: path:func, path/func, path::Class.method. A folder or file gives a table ranked worst first; a single
function (or `path:LINE` for a callback) gives a card: each metric against its limit, then every finding with its line and what to do.

Metrics and limits (.aix/config.yaml `style:` block; sources in .aix/meta-docs/conventions/readability.md)
  lines                  60   NASA/JPL one page; McConnell: a ceiling, not a target
  cognitive complexity   15   Campbell / SonarSource 2017: nesting and breaks in linear flow; built for readability
                              (a Python comprehension is a loop; Rust's `?`, match arms and guards are not branches:
                              checked against complexipy and rust-code-analysis, benchmark section 16)
  cyclomatic complexity  10   McCabe 1976: independent paths = tests needed
  nesting depth           4   Kernighan & Plauger, McConnell
  parameters              5   pylint default; McConnell's hard limit 7; a destructured object counts as its keys
                              (`({ a, b, c })` is three: what the function depends on, decided 2026-10-04 against ESLint's one)
  file lines            400
  leftovers             none  an import nothing in the file uses (JS/TS, Java, Python; a Rust `use` may carry a trait, the
                              compiler warns), a variable assigned and never read, a trailing parameter never read (one
                              before a used parameter is positional: a callback's contract). Not: `_` names, re-export
                              files, compat modules and names other modules import from this one, decorated (Rust
                              `#[...]` too), overriding, public or dunder methods, stubs, declarations without a body,
                              tests (fixtures arrive by name), req/res/next/err/event callbacks, `e=None` slots. A
                              closure may read a `const` declared below it. Swallowed exceptions in test files are
                              not reported: a test may catch to assert nothing more happens.
  swallowed             none  a catch/except that does nothing and says nothing; a bare `except:` whatever it does
                              (a statement or a comment inside the block is intent)
  bugs                  none  a mutable default argument (Python), an assignment inside a condition (JS; wrap it in its
                              own parentheses when you mean it), `==` on a String (Java)
  pass-through          none  a function whose only statement forwards its own parameters to one call: an envelope inside
                              an envelope (agents do it to satisfy the limits). Not one: a decorated function, a factory
                              naming a constructor, a trait/interface method, an adapter that adds, drops or reorders
Advice (not gated): naming (language casing, single-letter names outside loops), missing docstring on a public
function, magic numbers. Evidence for names: Lawrie 2006, Butler 2010, Hofmeister 2017.

Feedback is concrete: "72 lines: the deepest block is lines 40-58, extract it", "cognitive 31: biggest costs at
line 12 (loop, nesting +2) ...", "nesting 5 at lines 44-52: invert the condition and return early",
"6 parameters: group them into one object".

ABAP (2.21.47, style only so far): a unit is a METHOD, FORM, FUNCTION or MODULE up to its END word; statements end
with a period and `DATA: a, b.` is two; comments (`*` in column 1, `"` to the end of the line) and strings do not
count; lines from the head to the END word; cyclomatic by McCabe (IF, ELSEIF, each WHEN but OTHERS, LOOP, DO, WHILE,
a SELECT that ENDSELECT closes, AT, CATCH, CHECK, each AND/OR); cognitive by Campbell (a block and a CHECK cost 1 plus
their nesting, ELSE/ELSEIF 1, CATCH 1 plus the nesting outside the TRY, one per run of like operators, TRY is not a
level; a COND expression 1 plus nesting plus its further WHENs and ELSE, a SWITCH expression 1 plus nesting, 2.21.55); parameters from the definition (IMPORTING, EXPORTING, CHANGING; USING, CHANGING, TABLES of a FORM; the `*"`
block of a function module; RETURNING is the result); abapdoc `"!` above the definition is the docstring; a
`.testclasses.abap` file is a test. Hygiene (2.21.53): a CATCH with no statement and no comment is swallowed; a DATA,
STATICS, FIELD-SYMBOLS, CONSTANTS or inline DATA( ) that no statement but its declaration names is a leftover
(abaplint's definition; the components of a BEGIN OF ... END OF belong to their structure); an IMPORTING
parameter of a private or protected method never named is a leftover (public, interface and redefined methods keep
theirs); a method whose only statement forwards every parameter to one call is a pass-through. Section 27 against
abaplint's unused_variables. Checked against abaplint on abap2xlsx and abapGit (section 22 of
docs/tests/benchmark-engines.md): same statement counts, abaplint's own cyclomatic reproduced, ours kept as McCabe.
Names are case-insensitive, so no naming advice. Graph, dead code and clones read ABAP since 2.21.48 (aix help code graph); security does not yet.

C# (2.23.18): a unit is a method, a constructor, a finaliser, an operator, a property or event
accessor with a body (`Total.get`), a local function, or an expression body (`=> expr;`); a lambda counts inside the
unit that holds it; top-level statements are no unit. Names are `Type.Member`. The file is read without a parser:
strings of every form (regular, verbatim `@"..."`, raw `"""..."""`, interpolated) and comments do not count, what
the holes of an interpolated string compute does (`{(late ? "x" : "y")}` is a ternary); of an `#if` ... `#else`
the first branch is read. A brace that opens no block (an object, collection or array initialiser, a `switch` or
`with` expression, a property pattern) is no nesting level; the `?` of a nullable type (`string? name`) and `?.`
are no branch; `using`, `lock`, `fixed`, `checked` and `unsafe` blocks are depth but, like `try`, no nesting level
for cognitive complexity. Cyclomatic: 1 + if, for, foreach, while, each `case` label and each arm of a switch
expression, catch, `&&`, `||`, the pattern combinators `and` and `or`, `??`, `?:`. Cognitive complexity counts a
switch once, a run of `and` or `or` as a run of `&&` or `||`, and not `??` (shorthand). Parameters from the head (generic arguments and default values are not parameters). A
`///` comment above the head or its attributes is the doc comment; a member with `public`, `protected` or
`internal` is public. Tests: a folder or file ending in `Test(s)`, or `[Fact]`, `[Theory]`, `[Test]`,
`[TestMethod]`. Hygiene: an empty `catch`, a local assigned and never read (never a `using var`), a parameter of a
private method nobody reads (an attribute, `override`, `virtual` or an explicit interface member keeps its
parameters; `sender`, `e`, `args` and `cancellationToken` are a delegate's), a method that only forwards its
parameters. Naming advice: PascalCase. Generated files (`*.g.cs`, `*.designer.cs`, `*.generated.cs`) and `obj/` are
never read. The runtime line gives the C# version: `LangVersion`, else what the `TargetFramework` compiles by
default; modernise advice follows it (a switch expression and `??=` from C# 8, `?.` from C# 6). Checked against
Roslyn, the compiler's parser, on five real projects (section 33 of docs/tests/benchmark-engines.md): the same
units, parameters, paths and block depth in all 11,777 units; against SonarAnalyzer.CSharp 97 % of the units get
the same cognitive number and 95 % the same cyclomatic number. Where they differ: a ternary or a lambda adds no
nesting here, a local function is its own unit (Sonar counts it inside its parent), Sonar counts `?.` as a path
and `catch` not, and adds one for `goto` and for recursion. Graph, dead code, clones and
isolations read C# too (aix help code graph), and so do security and the taint paths (aix help code security).

Python is measured exactly (stdlib parser, Sonar's cognitive rules). JS/TS, Rust and Java are measured from
tokens and braces: lines, parameters (a list over several lines included) and nesting exact; cyclomatic as Checkstyle
counts it (each branch and each boolean operator); cognitive by Campbell's rules (a branch plus its nesting level,
`try` is not a level, one per run of like boolean operators, `else if` is one branch), checked against Checkstyle and
PMD on four Spring projects (docs/tests/benchmark-engines.md, section 13). A JS/TS unit is every function with a
block body: a declaration, a function or arrow assigned to a const, a property or `module.exports`, an object-literal
member, a class method, a class field holding an arrow, a getter or setter, and every callback (`app.get('/users')
callback (l.12)`, `describe('login') callback (l.9)`, `onClick prop (l.88)`: named by what it is passed to and its
line; `aix code style FILE:LINE` shows its card). Each is measured on its own code: a nested function's branches,
nesting and lines belong to the nested function, and a function's length is the lines it owns (section 14 of
docs/tests/benchmark-engines.md records both decisions against ESLint). An arrow without a block and an empty body
stay inside their parent. A TypeScript signature without a body is not a unit. Java and Rust: a lambda or closure
counts inside its method, as Checkstyle and PMD count it.

Modernise (advice tier, never gated): the report detects the runtime the project targets (pyproject
requires-python, .python-version, the venv, tsconfig target, engines.node, Cargo.toml, pom/Gradle, a .csproj's
LangVersion or TargetFramework; the header
names the source) and suggests only what that version enables: if/elif ladder -> match (3.10+), Optional[X] ->
X | None (3.10+), typing.List -> list (3.9+), assign-only __init__ -> @dataclass (3.7+), os.path -> pathlib,
toml -> tomllib (3.11+), a && a.b -> a?.b and x !== undefined ? x : d -> x ?? d (ES2020+), var -> const/let,
unwrap-only match -> let-else (Rust 1.65+), switch with breaks -> switch expression (Java 14+).
"Python on PATH (assumed)" means nothing in the project declares a version: declare it in pyproject.
  --gate      exit 1 if any function is over a limit or any file too long (advice never fails the gate)
  --all       full table instead of the top 30
  --report    also write docs/tests/code-style.md
  --selftest  known-answer cases (Sonar's example scores 9, a five-deep nest scores 5, ...)
Examples
  aix code style backend                       ranked table
  aix code style backend/app/notes/services/note_service:create   one function, full card
  aix code style frontend/src/app/App.tsx::handleSaveNote
The stack linters enforce the same limits in the editor: stacks/<lang>/tooling.
