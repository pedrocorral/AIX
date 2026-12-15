---
id: META-CONV-CLI
title: The aix command-line interface
read_when: You need to run a kit command (validate, coverage, task, skills) or wonder which project it acts on.
---
# The `aix` CLI

One command for every kit operation. `.aix/bin/aix` (bash, Linux/macOS) and `.aix/bin/aix.cmd` (Windows) call `.aix/scripts/aix.py`
(Python 3.9+, no dependencies). Agents run it instead of editing road-map files or runtime skill folders by hand.

## Which project it acts on
`aix` walks up from the current folder to the nearest `.aix/config.yaml` and re-executes **that project's**
`.aix/scripts/aix.py`, so every path resolves inside the project, never inside the kit checkout on PATH.
Outside any project only `help`, `about`, `version`, `install --into` and `skills registry` work.

## Commands
| Command | Does | When an agent uses it |
|---|---|---|
| `aix install [--copy]` | Link every enabled skill into `.opencode/ .claude/ .github/ .agents/ .cursor/` skills dirs; write pointer files and `STATE.md` if missing; prune dangling links | After adding, removing or editing skills |
| `aix self-install [--dry-run] [--no-profile]` (alias `aix install aix`), `aix self-update` | From a clone: link `~/.local/bin/aix`, PATH line in the shell profiles, verify; `self-update` pulls the clone. `install.sh` / `install.ps1` at the repo root clone and call it | First setup on a machine |
| `aix install --into DIR --from SOURCE` | Install from an origin: a path or git URL to an organisation's kit checkout (its `.aix/` is the payload, its `.aix/org/` and `.aix/custom/` the layers) or a bare layer folder (org layer only); `--from-org SRC` / `--from-custom SRC` take one layer from elsewhere; all recorded in config and followed by `aix upgrade` | Joining an organisation |
| `aix install --into DIR` | Copy the kit into an existing project, asking per existing item ([r]eplace keeps `.bak`, [s]kip, [m]erge adds missing files only, R/S/M for all, [a]bort); `--replace-all` / `--skip-all` / `--merge-all` when no terminal; `--yes` asks nothing else | Bootstrapping a project |
| `aix code security [PATH...] [--strict] [--gate] [--audit] [--report] [--selftest]` | Deterministic static checks mapped to VUL rows and CWEs (injection, shell/eval, deserialisation, secrets, TLS, debug, weak hashes/randomness, JWT/cookies, XSS/CSRF/CORS, logs, prompt injection, Dockerfile, dependencies). Findings to review, never proof; inline `aix: accepted VUL-…` records accepted risk; `--audit` writes `docs/security/audits/AUDIT-<date>-code.md`, the evidence the register needs | Before the security-audit-* skills; closing any task with attack surface; CI |
| `aix code licenses [--gate] [--report]` | The licence of every installed dependency from the metadata on disk (Python dist-info, npm node_modules, Cargo registry, Maven repository), classed permissive / weak copyleft / strong copyleft / proprietary / unknown; `--gate` fails while a copyleft, proprietary or unknown one is undecided; `.aix/config.yaml` `licenses_allow: [...]`, `licenses_known:` record the decisions |
| `aix code stats [PATH...] [--metric lines\|cognitive\|cyclomatic\|nesting\|params] [--report]` | Distribution of function sizes as a terminal histogram with fixed comparable bins, mean/sd/median/p90/p95/max, share over the limit, the largest functions and the files/folders pushing most over the limit | Design reviews; before and after a refactor; comparing projects |
| `aix agents [NAME...\|all\|--list]` | Which agents the project equips (claude, copilot, cursor, gemini, opencode, codex); checklist, detected ones preselected; `agents:` in `.aix/config.yaml`, no line = all; install and upgrade write only their folders and pointer files; `aix install --agents a,b` | A team that uses one or two agents |
| `aix agent claim [--force]\|release\|whoami\|list`, `set total N`, `get total`, `set lease 4h`, `get lease` | Seats (agent-001 ...) for several agents in one repository: claimed per session, bound locally, recorded in `docs/road-map/going-on/agents/`; stale seats taken over (dead process) or with `--force` (lease expired elsewhere); `aix task start` signs tasks and refuses one held by a live seat; `scope:` overlaps warned | More than one agent on the repo |
| `aix policy [list\|show NAME\|use NAME\|off]`, `aix check [--step ID] [--task ID]` | The development cycle: an ordered list of checks the tool runs and skills the agent performs, each required or advised; `anarchy` (also `none`, `nothing`, `freedom`) = no cycle, the default; a layer sets its default in `defaults.yaml`, a task its own `policy:`; `aix task done` runs the checks first | Making the cycle explicit and checked |
| `aix code find [--list \| --yes]` | Folders that hold code -> `paths.code_roots` in `.aix/config.yaml`, the default scope of every `aix code` command; checklist TUI; run by `aix install` too | A project whose code is not under backend/frontend/src |
| `aix code vulnerabilities [PATH...] [--taint] [--cve] [--history] [--commits N] [--strict] [--gate] [--audit] [--report] [--selftest]` | Deep checks: Python taint paths (input sources → sinks, one call deep, per file, sanitisers respected), known CVEs for pinned dependencies via OSV (network), secrets in git history. Findings name VUL row and CWE; `--audit` writes `docs/security/audits/AUDIT-<date>-vulnerabilities.md` | After `aix code security`; before the security-audit-* skills; release |
| `aix code style [TARGET...] [--all] [--gate] [--report] [--selftest]` | Readability per function against `.aix/config.yaml` limits (cognitive 15, cyclomatic 10, nesting 4, params 5, lines 60): ranked table for a folder/file, full card with line-numbered findings for `file:func` / `file::Class.method`; names, docstrings, magic numbers as advice. Evidence in `conventions/readability.md` | Reviewing or writing any function; CI |
| `aix docs validate` | Doc integrity: front-matter, INDEX completeness, IDs exist, links resolve, TS → FR, VUL statuses, field dictionary, **status drift** (`implemented`/`automated`/`mitigated` claimed without the matching code marker). Exit 1 on errors | Closing any task; pre-commit / CI |
| `aix doctor` | Installation health: skill links in every runtime, dangling links, pointer files, always-on sections consistent, extern provenance, `STATE.md` vs `going-on/`, Python, PATH. Fix per problem, exit 1 | Session start when something seems off; after `aix install --into` |
| `aix docs security [open\|validated] [--gate]` | Register state: rows not validated (worst first) with the audit skill to run, validated rows, rows whose status lacks evidence (audit report; ADR for `accepted`). `--gate` exits 1 if any row is open: the release check | Before an audit; closing a task with `security:` rows; release |
| `aix code graph` / `aix code complexity` `[PATH...] [--functions] [--dead] [--clones] [--roles] [--gate] [--max-distance N] [--report] [--selftest]` | The modularity metric: dependency graph (modules, or `--functions` for calls, in Python/JS/TS/Rust/Java), facades collapsed, edges into stable nodes free; A (the code) vs B (the ideal shape of the same nodes: leaves and composers, arcs downward, no cycle, no hub) = **the edits** CUT and SPLIT, each with its reason; plus cycles, upward dependencies, hubs, propagation cost, NCCD, folder Q. `--gate` fails on any cycle, upward dependency, or more than `--max-distance N` edits; `--selftest` runs known-answer cases; `--dead` lists dead modules (unreachable from entry modules) and, with `--functions`, Python functions never referenced (candidates, confirm before deleting); `--clones [--similarity PCT]` lists duplicated functions, exact groups by normalised structure and near-clones by winnowed fingerprints (the leaf never extracted; merge only when they share a purpose); `--report` writes `docs/tests/dependency-graph.md` | Design reviews; `review-code-review` on every diff; CI gate |
| `aix code isolations [PATH...] [--gate] [--report]` / `--propose [--depth N] [--write [--force]]` / `--review` / `--accept` / `--context PATH\|NAME` / `--codeowners [--write]` / `--requirements` | The declared isolations (`docs/requirements/isolations.yaml`): frontiers (how deep outsiders may reach into each part, nested by a dot; everything they do not limit is allowed); PENDING frontiers, HIDDEN imports, UNDECLARED files, BREAKING contract changes, DATA boundaries, GOVERNANCE (an accepted ADR carries the fingerprint of the rules and the recorded contracts). `--propose` drafts the frontiers from the code (all proposed); `--review` accepts or rejects each frontier; `--accept` records the contracts and writes the ADR a person accepts; `--context` tells an agent what it may use and read | Before an import across parts; CI gate; an agent before it edits |
| `aix code tests [PATH...] [--untested] [--gate] [--report]` / `--priority [--top N]` / `--affected [--base REF] [--plain]` | Every folder that holds code is a module; each module with the test files that import it directly (inline Rust/ABAP tests count) or NO TESTS; `--gate` fails on an untested module; `--priority` ranks functions by the call paths ending in them times cognitive complexity, untested first | Planning tests; `module-tests` policy step; before a release |
| `aix code affected [PATH...] [--base REF] [--plain]` | The tests a change reaches through the import graph; changed files no test reaches | Before running a suite; CI selection |
| `aix docs coverage` | Regenerate `docs/tests/coverage-matrix.md` from FR files, TS `covers:` and `@implements` / `@tests` markers | Closing a task; before release |
| `aix task new "T" [--bucket b]` / `start` / `block ID "why"` / `done` / `list` | Move `TASK-*` files through `pending → going-on ⇄ blocked → completed/YYYY-MM` and keep `STATE.md` in sync | `core-roadmap-task`, `core-session-handoff` |
| `aix skills [general\|specific] [category]` | Catalogue (see below) | Choosing a skill; checking what is always on |
| `aix skills info NAME` / `show NAME` | Details (group, level, runtimes, source) / the SKILL.md | Before invoking an unfamiliar skill |
| `aix skills enable\|disable NAME` | Link/unlink everywhere; recorded in `.aix/config.yaml` `disabled_skills`. `enable` on a registry skill not downloaded yet adds it first, as `add` does (same options); one downloaded before is only linked again | Trimming a project's skill set |
| `aix skills use NAME ID` / `use NAME default` | Pick which implementation of a class is linked; recorded in `.aix/config.yaml` `use:`; `default` returns to profile then layer precedence | An organisation ships two implementations of one class |
| `aix skills registry` / `add NAME [--on-demand\|--always] [--extra a,b] [--force]` / `remove` / `update [--force]` | Third-party skills (below); `add` and `update` scan the download and refuse one with a finding unless `--force` | Adopting caveman, ponytail, … |
| `aix skills security [NAME...] [--gate]` | Scan the skills and the instruction files (SKILL.md, scripts, AGENTS.md, CLAUDE.md, GEMINI.md, `.github/copilot-instructions.md`, `.cursor/rules`) for an injection, a fetch-and-run or an exfiltration shape | Before trusting a downloaded skill; CI |
| `aix skills always\|on-demand NAME` | Add/remove the always-on wiring for any skill | Making a behaviour permanent |
| `aix lessons [index\|check]` | The agents' lessons, `.aix/custom/skills/core/lessons-learnt-notes/`: one file per lesson under `lessons/`, the SKILL.md index generated from them; `check` reports missing fields, a stale index, more than 20 lessons. Created empty by `aix install` when missing, never copied | After `core-lessons-learnt` adds, merges or prunes a lesson |

`aix help COMMAND` (or `aix COMMAND --help`) prints the detailed help of one command; read it before using a command for the first time.

## Skill catalogue
`aix skills` prints `SKILL`, `STATE`, `DESCRIPTION` (description truncated to the terminal width, dropped on narrow terminals).

| State | Meaning |
|---|---|
| `recommended` | In the registry, flagged recommended, not downloaded. Listed first. |
| `available` | In the registry, not downloaded. Listed second. |
| `(*) always` | Named in `AGENTS.md`; applied in every session. |
| `on-demand` | Installed; invoked by name, by an orchestrator, or when its description matches. |
| `disabled` | Listed in `.aix/config.yaml` `disabled_skills`; not linked into any runtime. |

Two groups, usable as filters: **general** = behaviour that applies to every session (output style, decision
method); **specific** = does one job when invoked (all AIX skills). A skill declares `group:` in its front-matter;
extern skills take it from the registry. Adding a general skill makes it always-on unless `--on-demand`.

## Always-on wiring
No runtime has an "always apply this skill" switch; skills load by description match or by name. The only
mechanism every runtime honours is its instructions file, so `aix skills always NAME` writes an
`## Always-on skills` section into:

| File | Read by |
|---|---|
| `AGENTS.md` | Claude Code (via `CLAUDE.md`), opencode, Antigravity, generic agents |
| `.github/copilot-instructions.md` | VS Code / GitHub Copilot — points at `.github/skills/NAME/SKILL.md` |
| `.cursor/rules/aix.mdc` | Cursor (`alwaysApply: true`) — points at `.cursor/skills/NAME/SKILL.md` |
| `GEMINI.md` | Gemini CLI (its context file) — points at `.agents/skills/NAME/SKILL.md` |

`aix skills on-demand NAME`, `remove NAME` and disabling all delete the entry. Two always-on *style* skills
conflict; the CLI warns. Skills named in `AGENTS.md` by the session protocol (`core-session-resume`,
`core-sdd-workflow`, `core-session-handoff`, `core-conflict-resolution`) are always-on by definition.

## Third-party skills
`.aix/skills/extern/registry.json` maps a name to a GitHub repo, sub-path, group, licence, optional **class** and an **evidence** line
(who measured what, with caveats). An entry may carry `after_add`: what the person must still do themselves, printed last by `aix skills add` (impeccable: turning on its automatic check, which changes the agents' settings). Only entries with published measurements or wide, sustained adoption belong
there. `aix skills add NAME` downloads the repo tarball over HTTPS (no git), copies the sub-folder to
`.aix/skills/extern/NAME/`, rewrites the front-matter `name` to match, records provenance in `.aix-source`, links it
into every runtime. Extern skills keep their bare name (`caveman`, not `extern-caveman`) so slash commands match
upstream docs. `.aix/skills/extern/` is committed with the project; `aix skills update` re-downloads.

## Overriding a skill (layers)
A skill class is the folder name the runtimes link (`core-session-handoff`); its implementation is whichever layer
wins. A layer file whose class or id matches no kit name adds a new one (legitimate) and is reported: `aix doctor` prints a note, `aix docs validate` a warning; when the name is one edit away from a kit name it is an error with "did you mean", because a typo would otherwise add a second skill next to the kit's. Layers, later wins: kit `.aix/skills/` < organisation `.aix/org/skills/` (later slice) < person
`~/.config/aix/skills/` (terminal sessions only; never CI) < project `.aix/custom/skills/` (committed). A folder at
the same class path replaces; a new path adds a class; an empty `DISABLED` file removes one. The class
`description` must stay the same across implementations (it is what triggers the skill). `aix install` links the
winner and writes `.aix/index.json` (layer, id, version, content hash); `aix skills info NAME` and `aix doctor`
show which layer won and whether the linked content still matches. Implementations may carry `id:` and
`version:` in their front matter (`@acme/find-doc`, `1.0.0`).

## Classes, implementations, scoped instructions, profiles
A skill folder implements a **class** (`class:` in front matter, e.g. `testing/write-unit-tests`, or its path);
`name:` must be the class flat name; `id:`/`version:` name the implementation; `disable-model-invocation: true`
makes it manual-only (state `manual`). Several implementations may coexist across layers; the winner is
`use:` in `config.yaml` > the active profile > highest layer > canonical path, and `aix skills info` shows the
alternatives with the `use:` line to switch. A class that exists only in a layer is simply added under its name.
**Scoped instructions** live in a layer's `instructions/*.md` (front matter `id`, `description`, `applyTo` globs,
`always`); `aix install` renders them as `.github/instructions/aix-*.instructions.md` (Copilot), `.cursor/rules/aix-*.mdc`
(Cursor) and a `## Scoped instructions` section in AGENTS.md/GEMINI.md for every other runtime; generated files
are git-ignored. **Profiles** (`profiles/<name>.yaml`: router, instructions, skills) are saved sets of these
choices: `aix profile use NAME`. A single instruction is switched with `aix instructions enable|disable ID` (state in
`.aix/config.yaml` `instructions:` and `disabled_instructions:`); an explicit enable or disable wins over the profile. `aix rules` is an alias of `aix instructions`: Copilot and the
AGENTS.md spec say instructions, Cursor, Claude Code and Windsurf say rules; the files are the same thing. The organisation's text (`.aix/org/AGENTS.md`, or the project's `.aix/custom/AGENTS.md`) and then the lines of the profile's `router:` become the
`## Organisation` section of AGENTS.md, GEMINI.md and the Copilot pointer. See `aix help profile`.

## Instruction blocks (AGENTS.md is assembled)
AGENTS.md is not edited by hand: `aix install` assembles it from **blocks**, instruction files with `block: true`,
`section:` (the H2 title) and `order:`. The kit's own contract is six blocks under `.aix/instructions/agents/`
(`aix/agents/header`, `authority`, `rules`, `navigation`, `session`, `output`). A layer replaces a block by using
the same `id:` (an organisation can rewrite the session protocol or the output format) or adds a section with a
new id and order. The managed sections (`## Organisation`, `## Scoped instructions`, `## Always-on skills`,
`## Project notes`) are kept across renders; `## Project notes` is where a project writes by hand. `aix doctor`
reports a section that no block produced. Kit instructions marked `optional: true` (the stack standards
`aix/frameworks/fastapi-backend`, `react-frontend`, `kedro-pipelines`) apply only when a profile or `instructions:`
in config names them; the kit ships the profiles `fastapi-react` and `kedro` for that.

## Ownership (what `aix install` copies and `aix upgrade` may change)
One list, `.aix/scripts/payload.py`, says what the kit puts into a project; `aix install`, `aix upgrade`, the kit-file
manifest and `aix doctor` all read it. It names what travels, never what stays: anything unlisted (the kit's `tests/`,
`examples/`, `AIX-DEVELOPMENT.md`, `CHANGELOG.md`, `.aix/index.json`, `.aix/manifest.json`)
never leaves the kit checkout and is never touched by an upgrade.

| Mode | Paths | On install | On upgrade |
|---|---|---|---|
| owned | `.aix/bin scripts templates meta-docs instructions profiles policies`, `.aix/skills/<category>/`, `.aix/skills/INDEX.md`, `.aix/skills/extern/registry.json`, `CLAUDE.md` | copied; hashed in `.aix/manifest.json` | overwritten, removed if gone from the kit; a local edit is reported by `aix doctor` and marked in the plan first |
| merged | `AGENTS.md`, `GEMINI.md`, `.aix/config.yaml` | copied | kit text plus the project's parts: `## Always-on skills`, `## Project notes`, the managed sections; `disabled_skills`, `instructions`, `disabled_instructions`, `profile`, `use`, `source`, `style:` |
| seeded | `docs/` from `.aix/templates/docs/`, overlaid file by file by `org/templates/docs/` then `custom/templates/docs/`; pointer texts from `templates/pointers/` the same way | copied when absent | never touched |
| layer | `.aix/org/`, `.aix/custom/` (skills, instructions, profiles, `templates/docs/`, `templates/pointers/`) | copied when the origin has the folder | refreshed when the origin (or `--from-org SRC` / `--from-custom SRC`, recorded as `source_org:` / `source_custom:`) has it, left alone when it does not: `org/` replaced whole (`--merge-org` merges), `custom/` merged, files only the project has kept (`--override-custom` replaces it); ADR-0008 |

Not in the list, therefore the project's: `.aix/skills/extern/<downloads>`, runtime folders, your code.
Project-specific agent instructions therefore go in a `## Project notes` section of `AGENTS.md`, never elsewhere in that file.

## .gitignore and backups
`aix install`, `aix upgrade` and `aix agents` compare `.gitignore` with what AIX generates per machine, `.aix/`, the
selected agents' skills folders, `.github/instructions/aix-*`, `.cursor/rules/aix-*` (never anything under `docs/`),
print the missing lines and add them on a y/N (`upgrade --yes` answers yes; no terminal: printed, untouched). Lines
are appended once under a marker comment, never edited. Where AIX writes and a person's file or folder already sits,
it is renamed `<name>-bak` first (`.github/skills-bak`, `CLAUDE.md-bak`), never a parent folder such as `.github/`.

**Known limitation (decision of 2026-09-22, under discussion):** the whole `.aix/` is ignored, not only its
per-machine files. Consequences: the kit copy is not versioned with the project, so every teammate and every CI job
must run `aix install --into .` (with the same origin) before `aix docs validate` or the code gates work;
`.aix/custom/` (the project's own overrides) and `.aix/org/` (the organisation layer) are not committed either, so
they exist only where someone installed them; `aix doctor` cannot tell a teammate that their copy differs from the
project's, because the project has none. The alternative, ignoring only `.aix/index.json` and `.aix/manifest.json`
and committing the rest, is what the kit's own repository does. Switching later is one edit to
`.aix/scripts/gitignore.py` (`wanted()`) and a `git add .aix`.

## Rules for agents
- Never edit files under `.opencode/ .claude/ .github/skills .agents/ .cursor/skills`: they are generated links, present only for the agents the project selected (`aix agents`).
- Never edit `.aix/` except `config.yaml` and `skills/extern/`: it is the kit. A bug in a kit script is fixed in the kit repository and arrives with `aix upgrade`; `.aix/manifest.json` records the shipped checksums, `aix doctor` reports local edits, and `aix upgrade` marks them in its plan before overwriting.
- Never move `TASK-*` files by hand; use `aix task`.
- Run `aix docs validate` before every hand-off; `aix docs coverage` when a task closes; `aix docs security --gate` at release.
- Never change a VUL status without an audit report (`aix docs validate` fails); `accepted` also needs an ADR.
- Do not add registry entries without evidence; do not make a second style skill always-on.

### Registry skills and classes

An entry may carry `class` (`"coach/grill-me"`). Then `aix skills add grill-me` does not add a second skill next to the
kit's: it downloads the folder into `.aix/skills/extern/grill-me/`, rewrites the front matter (`name: coach-grill-me`,
`class: coach/grill-me`, `id: "@mattpocock/grill-me"`, upstream text otherwise untouched), records the class in
`.aix-source`, and selects it with `use: {coach-grill-me: "@mattpocock/grill-me"}` in `.aix/config.yaml`. The runtimes
see one folder, `coach-grill-me`, whose content is now upstream's. `aix skills info coach-grill-me` lists the kit's
version as the alternative; `aix skills use coach-grill-me default` goes back to it without deleting the download;
`aix skills remove grill-me` deletes the download and the selection; `aix skills update` re-fetches and re-applies
the rewrite. Entries without `class` (caveman, ponytail, karpathy-guidelines, impeccable) are things the kit has no class for and
keep their bare name. The class in an entry is the registry author's mapping, the same judgement an organisation makes
when it declares `class:` in its own skills; correct it in the entry if it is wrong.

