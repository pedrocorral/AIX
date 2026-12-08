aix code graph | complexity | dead | clones | isolations | tests | affected | style | defensive | security | vulnerabilities | stats   [TARGET...] [--gate] [--report]

Three tools on one engine (.aix/scripts/graph.py). All read the same dependency graph of the project's source
(Python, JS/TS, Rust, Java; modules, or functions with --functions); PATH... limits the folders. C#: style, graph, dead code, clones, isolations and tests; an edge is a type the file names (aix help code graph); security rules, taint paths and NuGet too (since 2.23.18). ABAP: modules are abapGit objects, edges the names a file uses, --functions resolves calls through declared types, security has its own rows (aix help code security), the taint walk follows a screen field, sy-ucomm, a remote function module's parameter or a request field to those sinks (aix help code vulnerabilities).
  aix code graph      the modularity metric: A (the code) vs B (the ideal shape on the same nodes) = the edits,
                      cycles, upward dependencies, hubs, propagation cost, NCCD, folder Q.  alias: complexity
  aix code dead       dead code: modules no entry point reaches; with --functions, Python functions never referenced
  aix code clones     duplicated functions: exact groups (same structure) and near-clones (--similarity PCT)
  aix code isolations the declared parts of the code and their frontiers (how deep outsiders reach), the contracts, the data
                      boundaries, governed by an ADR; --propose drafts them from the code, --context guides an agent
  aix code tests      every module of the tree with its own tests or NO TESTS; --priority: the functions to test
                      first (call paths ending in it x complexity, untested first); --affected: the tests a change reaches
  aix code affected   the tests a change reaches through the graph (--plain for a test runner); = aix code tests --affected
  aix code style      readability per function: lines, cognitive/cyclomatic complexity, nesting, parameters,
                      names, docstring, magic numbers; one function = a card with line-numbered advice
  aix code defensive  how guarded the Python is: typed functions, pydantic models and strict mode, outside data
                      reaching the code unchecked, None under an annotation, open() without with
  aix code security   static security checks mapped to VUL rows and CWEs; --audit writes the audit evidence
  aix code vulnerabilities  deep checks: Python taint paths, known CVEs (OSV), secrets in git history
  aix code licenses   the licence of every installed dependency, classed; --gate on copyleft, proprietary, unknown
  aix code sbom       the bill of materials (CycloneDX / SPDX) with licences and advisories, and the composition policy;
                      `aix blackduck` runs it with the gate
  aix code stats      histogram of function sizes (or any style metric) with mean/sd/percentiles and offenders
  aix code find       which folders hold code: a checklist that sets paths.code_roots in .aix/config.yaml, the
                      default scope of every command above (also run at the end of aix install)
--gate turns each into a CI check; --report writes docs/tests/dependency-graph.md; aix code graph --selftest
proves the arithmetic on known-answer cases. Details: aix help code graph | code dead | code clones | code isolations | code tests | code affected | code style | code defensive | code security | code vulnerabilities | code licenses | code sbom | code stats.
