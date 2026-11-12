---
id: aix/tools/stable
name: "Stable Build System, Library & Plugin Conventions"
description: "Use when creating, editing, or running build.ridgun, stable plugins (plugins/*.ridgun, .stable/plugins/*.ridgun), custom stable tasks, dependencies, or library/executable builds with stable."
applyTo: "build.ridgun,build.rg,plugins/**/*.ridgun,plugins/**/*.rg,.stable/plugins/**/*.ridgun,.stable/plugins/**/*.rg"
optional: true
---
# `stable` project manager, library & plugin conventions (`v0.9.29`)

Read and follow the `implement-stable-project` and `implement-code-ridgun` skills before editing `build.ridgun` or `plugins/*.ridgun`.

## 1. Pure-Ridgun Project Manifest (`build.ridgun`)
- `stable` never uses YAML, TOML, or JSON. Every project is configured by a pure Ridgun `build.ridgun` file at the repository root using natural space-separated `fn ::` declarations (`_`-separated names remain backward-compatible):
  ```ridgun
  fn :: project name => String
        project name =  "my_project"

  fn :: project version => String
        project version =  "0.1.0"

  -- "exe" (default executable), "lib" (.ridgunlib + ELF64 .so library), or "both"
  fn :: project kind => String
        project kind =  "both"

  fn :: main entry => String
        main entry =  "src/main/ridgun/my_project/main.ridgun"

  fn :: source dir => String
        source dir =  "src/main/ridgun"

  fn :: test dir => String
        test dir =  "src/test/ridgun"

  fn :: target dir => String
        target dir =  "target"

  fn :: dependencies => [String]
        dependencies =  []

  fn :: plugins => [String]
        plugins =  []
  ```

## 2. Standard `stable` CLI Commands
- `stable info` — Display project metadata, directories, targets, custom tasks, and active plugins from `build.ridgun`.
- `stable new <name>` / `stable init` — Scaffold a new executable Ridgun project (`build.ridgun`, `src/main/ridgun/<name>/main.ridgun`, `src/test/ridgun/test main.ridgun`, `.gitignore`).
- `stable new --lib <name>` / `stable init --lib` — Scaffold a reusable library project (`project kind = "lib"`, `src/main/ridgun/lib/<name>.ridgun` without `main`, `src/test/ridgun/test <name>.ridgun`).
- `stable check [file.ridgun ...]` — Type-check and run static `||` DAG + `RMM1`/`RMM2` analysis across all project modules in parallel (`||map`).
- `stable test` — Compile and execute all `src/test/ridgun/test*.ridgun` test suites in parallel (`||map`).
- `stable format [file.ridgun ...]` — Format `.ridgun` files into canonical 2D tabular alignment (`=>`, `=`, `->`) (`FR-TOOL-001`).
- `stable built [target]` — Compile native Linux ELF64 executables (`target/<target>`) or libraries (`when project kind == "lib"` or `"both"`).
- `stable built lib` (or `stable build lib`) — Compile reusable library artifacts (`target/<name>.ridgunlib` and native ELF64 `ET_DYN` shared object `target/lib<name>.so`) (`FR-COMP-006`).
- `stable run [args...]` — Compile and run the project's `main entry`.
- `stable install [target]` — Build and install native ELF64 binaries into `~/.local/bin/` and `bin/`.
- `stable deps` / `stable add <git_url_or_path>` — Synchronize dependencies declared in `fn :: dependencies => [String]` into `.stable/deps/` (direct dependencies in `.stable/deps/<dep>` always take priority over nested transitive `.stable/deps/<other>/.stable/deps/<dep>` folders).
- `stable tasks` — List all custom `fn :: task <name> => String` commands discovered in `build.ridgun` and loaded plugins.
- `stable plugins` — List all loaded `stable` plugin modules (`fn :: plugins => [String]`, `plugins/*.ridgun`, `.stable/plugins/*.ridgun`).
- `stable clean` — Remove compiled artifacts from `target/`.

## 3. Custom Tasks in `build.ridgun` (`FR-TOOL-003`)
- Any zero-argument function in `build.ridgun` whose name starts with `task ` (or `task_`) and returns `String` defines a custom `stable` subcommand:
  ```ridgun
  fn :: task serve => String
        task serve =  "./target/web_server --port 8080"

  fn :: task db migrate => String
        task db migrate =  "ridgunc run src/main/ridgun/db/migrate.ridgun"
  ```
- Running `stable serve` or `stable db migrate` evaluates the task function and executes the returned command string (appending any extra CLI arguments passed after the task name).

## 4. Extensible Plugins & Framework Commands (`FR-TOOL-003`)
- `stable` loads plugin `.ridgun` files from:
  1. `fn :: plugins => [String]` in `build.ridgun` (file paths or bare plugin names),
  2. `plugins/*.ridgun` in the project root,
  3. `.stable/plugins/*.ridgun` in the project's `.stable/` directory.
- A plugin `.ridgun` file can:
  1. Define `fn :: task <words...> => String` commands (automatically registered in `stable tasks` and runnable via `stable <words...>`),
  2. Or define an executable `fn :: main => ()` entrypoint (invoked directly via `stable <plugin_name> [args...]`),
  3. Or extend `StableCommand` using Ridgun's open type extension (`expand type StableCommand = ...`) and clause merging when building custom `stable` distributions.
