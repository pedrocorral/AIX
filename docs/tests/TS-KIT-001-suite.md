---
id: TS-KIT-001
title: The kit's automated suite
status: automated
---
# The kit's automated suite
Run: `aix self-test` (long form `python -m unittest discover -s tests`). Every test works in a temporary folder with
its own HOME, no prompts, the real launcher as a subprocess. Details: `tests/README.md` at the repo root.

| File | Proves |
|---|---|
| `test_kit.py` | the checkout installs, doctor and validate pass, the scripts pass the graph gate, selftests, the hand-off never repeats |
| `test_install.py` | exactly the payload arrives, manifest, links and pointers, idempotence, `--copy`, collisions, a copied skill folder refreshed in place, the unattended line, no install onto itself, links tried under a side name, a refused link straight to a copy |
| `test_upgrade.py` | upgrade from the previous release keeps the project's choices, adds files, flags local edits, applies without a confirmation |
| `test_layers.py` | `org/` and `custom/`: fork install, fork edit reaching a project, `--from`, `--from-org`, `--from-custom`; the `## Organisation` section holds the organisation's text and then the profile's lines, from the first install, in AGENTS.md, GEMINI.md and the Copilot pointer; a Windows path as a source |
| `test_lessons.py` | the lessons: created empty and linked, never in the kit checkout, index and check (stale, fields, cap), `custom/` merged and `org/` overridden on upgrade, `--override-custom`, `--merge-org` |
| `test_instructions.py` | enable/disable, rendered files, AGENTS.md blocks, profiles, `aix rules` |
| `test_skills.py` | list, info, `use`/`default`, disable/enable, registry listing; every command on one skill names `aix skills add` for a registry skill not added yet; a downloaded skill keeps the executable bit of its files and nothing else of their mode; `add` says last what an entry leaves to the person (`after_add`) |
| `test_checklist.py` | the terminal checklist on every system: keys (Windows and Linux/macOS), the screen, the plain-prompt fallback, no curses |
| `test_code.py` | `aix code find` and the code tools, hidden folders, the checklist through a pty, clones the same on every run |
| `test_migration.py` | a 1.x layout migrates on upgrade |
| `test_agents.py` | agent selection, deselection, backups, `--agents`, upgrade, checklist, every agent alone after install, replace-all and upgrade |
| `test_gitignore.py` | the .gitignore lines and the `-bak` backups |
| `test_runtime.py` | the first Python on PATH that runs; the Windows Store shortcut passed over |
| `test_selfinstall.py` | link, shell profiles, idempotence, dry run, refusal, `aix version`, the Windows wrapper in ASCII, the Windows user PATH value |
| `test_selfcommands.py` | `self-update` units and command, `self-test`, `install.sh`, doctor leftovers, one kit address, the origin note |
| `test_single_sources.py` | one source per shared list (extensions, skipped folders, agents' files, front matter); shared walkers; YAML blocks and comments |
| `test_help.py` | the help pages: Markdown per topic, aliases, unknown topic, usage/about, a layer replacing a page, output the terminal cannot write |
| `test_csharpgraph.py` | C#: edges from named types in visible namespaces, partial types as one node, the nearest project, calls by declared receiver type (members, return types, casts, indexers, initialisers, overrides), dead modules and methods, clones, the contract of a file |
| `test_csharpsecurity.py` | C#: the security rules, taint from an action parameter through an object initialiser into SQL of another file, minimal API and binding sources, sanitisers, the checked redirect, test projects listed and not gated |
| `test_csharpstyle.py` | C#: the lexer keeps code and blanks strings and comments, the units match what Roslyn lists, metrics, hygiene, the version from a `.csproj`, style on the fixture |
| `test_java.py` | Java: references without an import are edges, entry classes live, SQL assembled then executed is found |
| `test_wrappers.py` | pass-through wrappers found and legitimate shapes left alone, in five languages |
| `test_infra.py` | the file-level infrastructure and framework rules: workflows, dependabot, .npmrc, Dockerfile sudo, Kubernetes, compose, express sessions, page assets, Spring, postMessage; negatives quiet; root files scanned whatever the code roots |
| `test_precision.py` | the fixes the engine benchmark exposed: Java array and varargs parameter names, app.py clone groups gated, vendored libraries invisible to style and security, `?.` and `??` in the cyclomatic count |
| `test_sbom.py` | the bill of materials offline: CVSS arithmetic on published scores, purls, CycloneDX and SPDX shapes, severity from vector or label, licences from disk, the gate threshold, `aix blackduck` end to end |
| `test_nuget.py` | NuGet offline: a lock file, a restore and packages.config as whole trees, direct lines with central versions, properties and overrides, ranges unresolved and reported, licences from .nuspec files, the purl |
| `test_cve.py` | known CVEs offline: every manifest kind read (yarn v1/berry, Pipfile, Gemfile, composer, go.sum, pom with properties, management, parent, exclusions), resolution through a fake deps.dev with the disk cache, OSV batches of 1000, the version sort, the report note |
| `test_secrets.py` | the gitleaks rule set inside the kit: every rule compiles, keyword gate, entropy floor, allowlists, files that are secrets by name, one finding per line, whole-history walk with `--commits` as a bound, `[docs]` tag |
| `test_java_taint.py` | Java taint: binding annotations and servlet getters as sources, JDBC, exec, file, redirect, deserialisation and outbound sinks, sanitisers, multi-line heads and assignments, one call deep, PreparedStatement clean, the accepted marker, tags and gate |
| `test_js_taint.py` | JS/TS taint: 40 marked sinks found across five frameworks, the negatives clean, tags and gate |
| `test_two_line.py` | a string assembled on one line and used by a dangerous call later is found, in four languages; the negatives stay clean |
| `test_registry.py` | registry downloads (network) |
| `test_dead.py` | dead code and clones on the shapes real projects have: conventions, containers, nested roots, re-exports |
| `test_hygiene.py` | leftovers, swallowed exceptions and known bugs found, the legitimate shapes left alone, in four languages |
| `test_ideal.py` | B built from A with known answers; the distance and its edits in the report and the gate |
| `test_funcgraph.py` | function-level graphs for JS/TS, Rust and Java with known answers |
| `benchmark/engines.py`, `benchmark/report.py`, `benchmark/owasp.py` | not in the suite: the benchmark of the code tools against external engines on the extended projects (`docs/tests/benchmark-engines.md`); needs the engines on disk and the network |
| `test_extended.py` | the code tools on fifteen real projects from a cache outside the repo (`aix self-test --extended`): no crash, time limits, recorded numbers, documented vulnerabilities found |

Not covered: planted findings for `code security|vulnerabilities|dead|clones`; `aix task`; the docs gates; always-on
wiring; the person layer; macOS (never run); Windows (run under Wine only, 2.23.25: all but the two tests that clone the kit, where `git clone` itself fails under Wine; `install.ps1` never run); the agents actually reading the files.
