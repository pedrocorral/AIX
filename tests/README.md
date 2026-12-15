# AIX test suite

Tests of the kit itself. They live here, outside the payload (`.aix/scripts/payload.py` lists what travels; `tests/`
is not in it), so no project ever receives them.

## Run

```bash
aix self-test
```

From the clone `aix self-install` set up. `aix self-test agents` runs one file, `--network` adds the registry
downloads, `-q` hides the per-test lines. The long form is `python -m unittest discover -s tests -v`.

No dependency beyond Python 3.10+. Add `AIX_TEST_NETWORK=1` to run the registry download tests (one file: `python -m unittest discover -s tests -p test_registry.py`). Windows runs the
same command with `aix.cmd`; the tests that need a pseudo-terminal (the checklists, the y/N questions) are skipped there, and on any system the tests that need `git` are skipped when it is not installed. The suite runs only when someone runs it; there is no CI workflow.

## How a test works

Every test creates a temporary folder and works only inside it: a temporary `HOME` (so `~/.local/bin`, `~/.cache/aix`
and the person layer are never touched), `CI=1` and `AIX_NO_USER=1` (no prompts, no checklist, no person layer), and
the real launcher `.aix/bin/aix` run as a subprocess. Assertions are on the exit code, lines of output and files on
disk. The exception is `test_kit.py`, which runs `aix install`, `aix doctor` and the gates on the checkout itself,
as a developer does.

The kit is installed into the temporary folder from this checkout, from a copy of it playing an organisation's fork
(`helpers.make_fork`), or from the previous tagged release checked out as a git worktree (`helpers.previous_kit`,
skipped when git or a tag is missing).

## Files

| File | Covers |
|---|---|
| `helpers.py` | `run`, `install`, `upgrade`, `project_cmd`, `assert_healthy`, `make_fork`, `previous_kit`, `fixture`, `Terminal` (the launcher in a pseudo terminal); every `aix` a test runs has no keyboard and a time limit (`AIX_TEST_LIMIT`, 300 s) |
| `fixtures/` | small template folders: a flat project, a three-project folder, a bare custom layer ([README](fixtures/README.md)) |
| `test_kit.py` | the checkout: install, doctor, validate, graph gate on the scripts, selftests, help, the guide; the hand-off to a project's copy never repeats |
| `test_install.py` | a fresh install: exactly the payload, manifest, links and pointers, idempotent, `--copy`, collisions; a copied skill folder refreshed in place; the unattended line run twice from inside the project, a project's copy refusing to install onto itself; a link that leads nowhere tried only under a side name (the folder a plain copy), a refused link straight to a copy, a working link at the folder |
| `test_upgrade.py` | from the previous release: files added, profile/instructions/`code_roots`/notes kept, local edit flagged; applied without `--yes` and without a terminal (no confirmation) |
| `test_layers.py` | `.aix/org/` and `.aix/custom/`: fork install, a fork edit reaching the project, `--from`, `--from-org`, `--from-custom`; the `## Organisation` section holds the organisation's text and then the profile's lines, from the first install, in AGENTS.md, GEMINI.md and the Copilot pointer; a Windows path recorded as a source |
| `test_instructions.py` | enable/disable, rendered Copilot and Cursor files, AGENTS.md blocks, profiles, `aix rules` |
| `test_skills.py` | list, info, `use`/`default`, disable/enable, registry listing; every command on one skill names `aix skills add` for a registry skill not added yet; a downloaded skill keeps the executable bit of its files and nothing else of their mode; `add` says last what an entry leaves to the person (`after_add`) |
| `test_checklist.py` | the terminal checklist on every system: move, toggle, all/none, apply, cancel; the screen as drawn (one line per row, the cursor row reversed, colours, the count); Windows arrows through msvcrt, Ctrl+C; Linux/macOS arrows and Escape; plain prompts where no terminal can be set up; no script imports curses |
| `test_code.py` | `aix code find` (list, yes, the checklist through a pseudo-terminal), every code tool, hidden folders, the clone report the same under another hash seed |
| `test_depedges.py` | the module graph's edges per language: JS comments, dynamic imports, workspaces, `.js` -> `.ts`; Rust use trees, inline modules, `#[cfg(test)]`, workspace crates, re-exports, globs, ownership; Java shadowing, Javadoc imports, qualified names; Python dynamic imports; the nested YAML reader |
| `test_codetests.py` | `aix code tests`: a module's own tests, inline Rust tests, a test that imports nothing, the gate, reach through a cycle, the priority order, calls out of a loop counted once, a method's complexity in any language, the name credit from an anonymous callback, `--affected` |
| `test_isolations.py` | `aix code isolations`: frontiers (accepted, rejected, proposed, none), the family rules, declaration errors, what nothing uses, the proposal (frontiers from today's reach, defects left out), the review checklist through a pseudo-terminal, merging new suggestions, contracts, data boundaries, governance and CODEOWNERS, deleting governed rules and their retirement, the command end to end, `aix code affected` (two changed files, a project inside a larger repository) |
| `test_isolations_review.py` | the cases the review of 2.22 and 2.23 found: one block rewritten (a data entry of the same name, 4-space indent, a comment inside, `api/`), `#` in a YAML value and duplicate keys, malformed declarations, a folder with a dot, two roots of the same name, scalar data values, owner lists, a local of one function, signatures with brackets |
| `test_migration.py` | a 1.x layout generated from a fresh install migrates on upgrade |
| `test_agents.py` | `aix agents`: list, names, aliases, only the selected folders and pointers, deselection removes AIX files and keeps a person's, `--agents` at install, upgrade keeps the line, the checklist through a pseudo-terminal; for every agent in the table, that agent alone leaves no file of another after install, replace-all and upgrade, and an upgrade cleans what an older release left |
| `test_gitignore.py` | missing lines printed without a terminal, added on `upgrade --yes` and on a y answer, once; a person's `CLAUDE.md` and `.github/skills` kept as `-bak` |
| `test_runtime.py` | the Python that runs: a `python3` on PATH that prints nothing or cannot start (the Windows Store shortcut) is passed over for `python`; a working `python3` first; none that runs |
| `test_selfinstall.py` | link, profile lines per shell, idempotence, foreign file kept, stale link replaced, dry run, refusal from a project, `aix version` naming both copies; the bytes of the Windows wrapper for a user folder outside ASCII; the user PATH value written on Windows (an absent or empty PATH, `%VAR%` entries kept, never twice) |
| `test_docs_split.py` | projects seeded from `.aix/templates/docs`, the kit's own `docs/` never travels, upgrade leaves docs alone, org/custom overlay the seed and the pointer texts |
| `test_selfcommands.py` | `aix self-update`: its units (`is_git_clone`, `version_of`, `git_pull` ok and failing, `update_message`) and the command against a local origin, `aix self-test` on one file and refused from a project, `install.sh` end to end with a local repository, doctor's leftover warning; the kit's address the same in config.yaml and both installers, the origin note (never re-points) |
| `test_single_sources.py` | one source per shared fact: no script writes its own list of code extensions, skipped folders or agents' files, nor its own front-matter split; the shared walkers (`files_of`, `first_per_line`) and the YAML blocks (`>`, `|`, `#` after a space only) |
| `test_help.py` | output a terminal cannot write does not stop a command; `aix help <topic>` is the Markdown page, aliases and sub-commands, the unknown-topic list, usage and about from the pages, a custom layer replacing a page |
| `test_csharpgraph.py` | C# in graph, dead code, clones and contracts: an edge is a named type in a visible namespace (usings, a project's global usings), an extension method, a full name, an attribute; the nearest project wins; a partial type is one node; calls through the declared type of the receiver and an interface to its implementation, property reads and setters, dotted names, the return type of a call, a cast, an indexer, an object initialiser, the nearest declaration and what overrides it, a static call through an alias; dead modules and methods, the clone pair, the contract of a file, on the fixture |
| `test_csharpsecurity.py` | C# in `aix code security` and the taint paths: the rules on one file (random, hash, cookie, token validation, TLS, deserialisation, a password in a connection string and not a placeholder, SQL from a verbatim string), an action's model through an object initialiser into `CommandText` of a repository, a minimal API handler, `[FromQuery]`, `Request.Query`, the accepted marker, `int.Parse`, `Url.IsLocalUrl`, a `.Tests` project listed and not gated |
| `test_csharpstyle.py` | C# in `aix code style`: the lexer (every string form, holes of an interpolated string kept as code, comments, preprocessor), the units and their numbers (nullable `?` is no branch, an initialiser no block, `using`/`lock` no nesting level), hygiene and pass-through, the language version from a `.csproj`, the switch paths, patterns and `??` as settled against Sonar, modernise advice by version, the fixture through the tool, the other tools leaving `.cs` alone |
| `test_nuget.py` | NuGet in the CVE check, the bill and licences: `packages.lock.json`, `obj/project.assets.json` and `packages.config` hold a project's whole tree; else its `PackageReference` lines (the version from the line, `VersionOverride`, a property, `Directory.Packages.props`); a floating version or a range is unresolved and a VUL-DEP-001 finding; licences from the `.nuspec` of the packages folder (expression, licence URL, a file is unknown) |
| `test_java.py` | the code tools on a Maven project: same-package and wildcard references are edges, entry classes are not dead, the two-line SQL shape is a finding, runtime and modernise advice |
| `test_wrappers.py` | pass-through wrappers in Python, JS, TS, Rust and Java: 25 flagged, 30 legitimate shapes (named expressions, factories, adapters, decorated, trait and overridden methods) not; gate, table count and card |
| `test_js_taint.py` | JS/TS taint on Express, Next, React/browser, Node CLI and Koa samples: every marked line found with its CWE, every other line clean (sanitisers, parameter arrays, argument lists, constants, callbacks, scopes); accepted marker, test tag, gate count, Python untouched |
| `test_two_line.py` | assembled-then-used in Python, JS, Java and Rust: every sink kind once, the negatives (no literal, reassignment, argument list, no shell, no sink), the 40-line reach, the accepted marker, the two-line snippet |
| `test_registry.py` | download of a classed and a bare registry skill; a skill with a launcher (impeccable) passes the scan, its launcher can be run and `add` ends with the note about its automatic check (network only) |
| `test_dead.py` | nested code roots measured once (no self-clones); Django, Cargo, Maven and tooling conventions live; Java container classes live; re-exports are uses; public dead functions tagged; a plain unused file still reported |
| `test_hygiene.py`, `hygiene_samples.py` | leftovers, swallowed exceptions and known bugs in Python, JS, Rust and Java: every finding once, every exclusion once (re-export files, `_` names, framework-called and overriding functions, stubs, intent inside a catch, parenthesised assignment), gate counts and card |
| `test_ideal.py` | the ideal graph B and the distance A -> B: a tree is 0, a direct arc is not an edit, one cycle one cut with its members, one upward arc one cut, one hub one split, a root never split; the report, the gate, `--roles`, the resolved-calls ratio |
| `test_funcgraph.py` | function graphs by tokens for JS/TS, Rust and Java: chain, cycle, `this`/`self`, `Class.m`/`Type::m`, named and module imports, an unknown receiver left out; exact nodes, arcs and resolved ratio; Python unchanged |
| `test_extended.py` | `aix self-test --extended`: every code tool on twelve real projects (`extended/projects.json`, pinned commits, cloned into `~/.cache/aix/extended/`, never into the repo): no traceback, under 120 s per tool, numbers within 10 % of `extended/expected.json` (`--record` accepts them), the documented vulnerabilities of `extended/known.json` found |

## Extended tests

`tests/extended/` holds three small files: `projects.json` (twelve projects, URL, ref, pinned commit), `expected.json`
(the recorded numbers per project and tool) and `known.json` (documented vulnerabilities of the four vulnerable-by-design
apps, verified line by line at the pinned commit, with the tool that must find each). The projects themselves live in
`~/.cache/aix/extended/<name>-<commit>/` and are never part of this repository. The test is skipped unless
`aix self-test --extended`; the first run needs the network. After a deliberate change in a tool, review the new
numbers and run `--extended --record`.

## Not covered

Whether VS Code, Claude Code, Cursor, Gemini CLI or opencode actually pick up the rendered files and trigger the
skills. That is a manual check per runtime.
