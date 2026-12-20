---
name: forgemcp-assess-change-impact
description: Assess the impact of a proposed C/C++ symbol, header, or API change through ForgeMCP without making edits. Use to find consumers, identify compatibility boundaries, and prepare an implementation and verification plan.
---

# Assessing change impact

Prepare an evidence-based plan of affected files, consumers, and checks while
leaving source files unchanged. Distinguish proven dependencies, likely links,
and areas the available tools do not cover.

A verification plan must preserve each check's intended outcome. A source
consumer is not automatically a target that should build successfully:
negative fixtures and malformed analysis anchors need different checks.

## Context and tools

- Discover the current ForgeMCP tools and their schemas/instructions. Use ForgeMCP
  for supported reading, search, Git, and semantic analysis operations. An
  alternative is allowed for an established unsupported operation, unavailability,
  or malfunction; explain the specific exception.
- Establish the object and proposed change from the request and code: a name,
  signature, behavior, layout, ownership, or lifetime change may have different scope.
- Read project instructions, the relevant header/implementation, and tests.
  Use `workspace_list`, `workspace_find_files`, `workspace_read_file`, and a narrow
  `workspace_text_search` instead of reading the entire tree.
- If Git is available, `git_status` and `git_diff` account for existing changes.
  Do not include staging, commits, restore, stash, or branch switching.

Use managed paths `project/...` and `storage/...`. External `root/...` locations
may appear as symbol locations: reading requires elicitation, and writing is
forbidden. A declined read marks an analysis boundary, not a reason to bypass it.

## Establish the symbol and analysis availability

Find candidates with `clangd_workspace_symbols`, and establish the declaration and
type with `clangd_hover`, `clangd_definition`, and `clangd_document_symbols`.
Distinguish overloads, namespaces, and same-named entities. clangd coordinates use
one-based lines and zero-based Unicode code-point offsets in the current text.

Position-based clangd tools take a nested `position={"line": ..., "character": ...}`;
do not pass `line` and `character` as top-level arguments. Check the current
tool's schema rather than transferring another tool's argument shape.
Read the current excerpt and place the position inside the exact identifier,
not its namespace, punctuation, or a parameter type.
If a reference query is empty, first verify the position and symbol identity
with hover/definition before attributing the result to index or coverage limits.

Obtain configuration IDs through `clangd_configurations` and profiles through
`cmake_profiles`. Their identifiers are not interchangeable. Empty `configurations`
selects all available contexts; it is not an enumeration of every possible build.

The new version configures in the background at startup. For a strictly read-only
request, do not start additional configure/build/test operations: describe the
limits of available contexts. If the request allows preparing analysis, run
`cmake_configure` for the required existing profiles when inputs are unconfirmed
or outdated. State that configure creates build artifacts. For CMake, omission/null
means all profiles and `profiles=[]` is invalid. An existing database alone does
not prove freshness, and the first empty clangd list may precede startup configure.

## Map the impact

1. Get `clangd_references` for the selected symbol in relevant available
   configurations. Read meaningful usage sites; references are not automatically
   a complete call graph.
2. Find textual uses in macros, include directives, strings, bindings, tests,
   and documentation. Mark them separately from semantic references. For a header,
   trace direct includes and known target consumers through CMake.
3. Examine the public boundary: exported headers, virtual interfaces, serialization,
   and documented external clients when relevant to the change. Do not promise
   ABI compatibility based on local references.
4. Connect confirmed consumers to known targets and tests from project files.
   Before proposing a check, establish its purpose and expected outcome from
   CMake and project documentation. Distinguish ordinary successful builds/tests,
   intentional failure fixtures, and sources used only for analysis.
   For a target excluded from the default build, read why it is excluded;
   `EXCLUDE_FROM_ALL` alone does not establish the category. Do not add an
   explicit successful-build requirement merely because references occur there.
   If sources deliberately contain errors for analysis, plan relevant semantic
   queries and a before/after diagnostic comparison that preserves known errors,
   rather than a clean build or an error-free diagnostic result. If the purpose
   is unclear, mark the check as unresolved rather than promising success.
   Do not invent target-inspection, call-hierarchy, or type-hierarchy tools merely
   because those capabilities exist in the clangd protocol.
5. Compare differing answers across configurations. Retain configuration IDs and
   groups of identical answers without conflating configuration coverage.

Do not delete the symbol or change the API to test an assumption. The background
index may be incomplete; fresh diagnostics for one file do not mean the whole
project index is ready. Empty references do not prove that code is unused.

## Result

Before finalizing the verification plan, label each proposed target/test check
with its purpose and expected outcome: ordinary success, intentional failure,
analysis baseline comparison, or unresolved. A plan that demands success from
known malformed analysis sources is not ready to hand off.

Reconcile any reported counts with the actual returned locations and the
consumer map. References may include declarations and definitions; search
matches count lines, not necessarily call expressions. If a count has not been
checked, list the concrete locations without inventing a total.

Provide a "consumer → dependency type → evidence → change plan" map with code
locations. List known targets, specific tests, and configurations for future
verification; distinguish contractually required changes from hypotheses.
Separately identify analysis coverage, unresolved external dependencies, and
questions that materially affect the decision. Run builds and tests only if
they belong to the requested task; do not conceal their absence by calling
the change "safe".
