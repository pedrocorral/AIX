---
id: META-GUIDE-CODE
title: The code tools
---
# 9. The code tools

All of them read the same folders: `paths.code_roots` in `.aix/config.yaml`, set by `aix code find`. When none of
the configured folders exists they scan the whole project and say so. A path on the command line narrows any of
them: `aix code style backend`. Python, JavaScript, TypeScript, Rust, Java and ABAP are parsed (C# since 2.23.18: style, graph, dead code, clones, security rules and taint paths, NuGet in the CVE check, the bill and licences). C# has no import of a file: an edge of the graph is a type the file names, and the files of a partial type are one node (`aix help code graph`).

## Which folders: `aix code find`
Lists every top-level folder with source files, and the root itself when files sit there, with files per language
and the project marker (`pyproject.toml`, `package.json`, `Cargo.toml`, `pom.xml`, a `.csproj`). A checklist writes the choice;
`--list` only prints, `--yes` accepts everything. `aix install` runs it at the end.

## Licences: `aix code licenses`
Reads the licence of every installed dependency from the metadata on disk and classes it. Strong copyleft,
proprietary and unknown licences fail the gate until you decide: `licenses_allow: [...]` accepts an id, `licenses_known:`
records what you read in a LICENSE file. The skill `security-audit-licenses` does the reading.

## Modularity: `aix code graph` (alias `complexity`)
Builds A, the dependency graph between modules, and B, the ideal shape of the same nodes: every node a leaf or a
composer, arcs only downward, no cycle, no hub. The distance from A to B is a list of edits with reasons: CUT an arc
that closes a cycle or points upward, SPLIT a node that is both used everywhere and orchestrating. Zero edits means
the code already has the ideal shape. Also: stable nodes, propagation cost, NCCD, the folder modularity Q.
`--functions` does the same for functions, in the four languages, and says how many calls it could resolve; `--roles` lists every
node's level and role. `--gate` fails on any CUT; `--max-distance N` caps the edits. `--report` writes
`docs/tests/dependency-graph.md`. Each edit names the refactor skill that does it: `refactor-cycle`, `refactor-hub`.

## Isolations: `aix code isolations`
Names the parts of the code (a domain, a layer, a persistence and its implementations) in
`docs/requirements/isolations.yaml`, how deep code outside each part may reach into it (its frontiers: `"."` limits
it to its top level, an accepted folder opens the way down to it); everything they do not limit is allowed. A dot
nests a part in its parent (`app.persistence.postgres`), and a part may set its own frontiers inside its parent's.
`--propose --write` drafts the declaration from the code: frontiers at the deepest folders outside code reaches
today, all proposed. `--review`
accepts or rejects each frontier in a terminal checklist. `--accept` records the public names outsiders may reach (the
contract) and writes an ADR a person accepts: the gate fails until an accepted ADR carries the fingerprint of the
rules, so an agent cannot widen them to pass. The check reports PENDING frontiers, HIDDEN imports, UNDECLARED files,
BREAKING contract changes and DATA boundaries (declared fields kept inside their parts and out of logs and HTTP
calls). Before editing, an agent runs `--context PATH` for the files it may read and the parts it must not use.
`--codeowners --write` turns the owners into CODEOWNERS; `--requirements` maps `@implements` markers onto the parts.
`aix code affected` lists the tests a change reaches through the same graph. Rules: `architecture/isolations.md`.

## Tests by module: `aix code tests`
Every folder that holds code is a module, and every module needs its own tests: a test file that imports it
directly (Rust's `#[cfg(test)]` and ABAP's `FOR TESTING` count as inline tests). `aix code tests` prints the module
tree with each module's test files and marks the others NO TESTS; `--untested` lists only those, `--gate` fails on
them (the advised `module-tests` step of the standard and release policies). `--priority` ranks the functions to
test first from the call graph: the call paths that end in a function (every branch through every caller) times
its cognitive complexity, untested first; a test calling a function by name in a file it imports tests it. `--affected` is
`aix code affected`. A test that drives the code over HTTP or a subprocess imports nothing and is credited to none.

## Dead code and clones
`aix code dead` lists modules no entry point reaches and, with `--functions`, Python functions never referenced.
`aix code clones` lists duplicated functions: exact groups and near clones (`--similarity PCT`). Skills:
`refactor-dead`, `refactor-clone`.

## Readability: `aix code style`
Per function: lines, cognitive complexity, cyclomatic complexity, nesting depth, parameters, plus names, docstring
and magic numbers as advice. Limits live under `style:` in `.aix/config.yaml`, with their sources in
`readability.md`. Tests get double the line limit; decorated functions have no parameter limit; HTTP status codes are
not magic numbers. It detects the runtime version and suggests modern constructs the floor allows (`match`,
`X | None`, `?.`, `let-else`). `aix code style FILE:FUNCTION` prints one function as a card with line-numbered
advice. `--gate` fails on any function over a limit. Skills: `refactor-readability`, `refactor-modernise`.

## Guards: `aix code defensive`
Python only for now. Four counts: functions fully typed and functions with no typed parameter; pydantic models, how
many are strict, value rules, validators and `@validate_call`; doors, the places outside data enters (`json.load`,
`request.form`, a FastAPI handler parameter) and how many reach the code unchecked; asserts in production code and
`open()` without `with`. Listed spots carry the fix. `--gate` fails on a function returning None under an
annotation that promises a value and on an `open()` neither managed, returned nor closed; the rest is advice. The
recommendation lines say what the counts call for: annotate first, add pydantic, make it strict, close the doors.
Skill: `implement-code-python`.

## The shape: `aix code stats`
A terminal histogram of function sizes, or of any style metric with `--metric`, with mean, spread, percentiles,
the share over the limit, and the largest functions, files and folders.

## Security: `aix code security` and `aix code vulnerabilities`
`security` runs deterministic pattern checks mapped to the `VUL-*` rows and CWEs: findings to review, never proof.
`--audit` writes the audit report the register needs as evidence; `--gate` for CI. A line `aix: skip-security-scan`
in a file's first lines excludes it; `aix: accepted VUL-…` marks an accepted finding.
`vulnerabilities` goes deeper: Python taint paths from an input to a dangerous call, known CVEs of pinned
dependencies (OSV, needs network), secrets in git history. `--audit` writes the report.

## Reports and gates
`--report` on graph, style, security, stats and vulnerabilities writes under `docs/tests/`; those files are
generated and ignored by git. The gates, `aix code graph --gate`, `aix code isolations --gate`, `aix code style --gate`,
`aix code defensive --gate`, `aix code security --gate`, `aix docs security --gate`, exit 1 for CI.
