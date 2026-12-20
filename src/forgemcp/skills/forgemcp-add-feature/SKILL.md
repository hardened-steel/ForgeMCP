---
name: forgemcp-add-feature
description: Implement a new capability in an existing C/C++ project through ForgeMCP, from finding extension points to code, CMake integration, and tests. Use for behavior changes, rather than navigation alone or environment repair.
---

# Adding a feature to a C/C++ project

Implement the requested behavior within the existing project structure. Choose
tools according to the actual code structure and the user's completion criteria.

## Initial state

1. Discover the current ForgeMCP tools and read their schemas and server
   instructions. Use ForgeMCP for supported file operations, analysis, Git, CMake,
   and tests. An alternative is allowed only for established unavailability,
   malfunction, or an unsupported operation, with an explanation of the exception.
2. Read the project instructions, behavior description, and nearest tests. If Git
   is available, get `git_status` and the relevant `git_diff` to account for existing
   changes. Do not include commits, staging, or clearing edits in the task.
3. Find a similar capability through a narrow `workspace_text_search` and
   `workspace_find_files`. Then use `clangd_workspace_symbols`, `clangd_definition`,
   `clangd_hover`, and `clangd_references` to establish actual relationships.
4. Get `cmake_profiles` and `clangd_configurations`. Startup configure runs in the
   background; do not declare analysis unavailable from the first empty list.
   For outdated inputs or a confirmed configure problem, explicitly configure
   the selected profiles.

Do not invent a tool for listing CMake targets: obtain them from build files,
presets, documentation, and previously returned results. Do not confuse a CMake
profile name with a clangd configuration ID or construct IDs yourself.

## Choose the change points

- Establish the observable result: which inputs are added and what should change
  in the output. Clarify material gaps in the specification while continuing
  independent work that does not depend on the answer.
- Trace the existing execution path and registration/dispatch sites. Supplement
  clangd references with reading: macros, generation, and strings can hide links.
- Choose the smallest set of production files, tests, and CMake files sufficient
  for the behavior. Follow the established style; do not build a general framework
  for a single example.
- Identify target names, related tests, and configurations from project data.
  An empty reference list does not prove that there are no consumers.

## Implement

Use `project/...` and `storage/...` paths. External `root/...` locations cannot be
modified; explicit reads require elicitation. Create parent directories with
`workspace_mkdir`, new files with `workspace_write_file`, and local changes with
`workspace_edit_file` using unique context. If an exact replacement conflicts,
reread the file instead of overwriting it unconditionally.

Add code and tests that distinguish old and new behavior. Connect new source files
and tests to existing targets and the established test framework. Do not add new
infrastructure when the existing infrastructure is sufficient.

A change to CMake inputs or a structural operation involving dependent globs may
withdraw clangd contexts. After such edits, run `cmake_configure` and then obtain
current IDs. Ordinary source and header edits usually preserve contexts; configure
after every line is unnecessary.

## Verify behavior

1. Get fresh diagnostics for changed C/C++ files. Workspace annotations belong to
   a particular result, and a saved resource does not update.
2. Build the required targets through `cmake_build`, then run related tests through
   `cmake_test`. `names` are exact CTest names. After localizing the issue, check
   applicable available profiles and note coverage limits.
3. Check every result's `error`. Use `process_get` only when the result has a
   non-null `process_id`. Otherwise check `error` for missing prerequisites.
   Compilation errors and failing tests do not permit bypassing ForgeMCP.
4. When runtime behavior is unclear, use discovered debugger tools if appropriate
   to the task. Debugging does not replace building and testing the result.

For CMake, omission/null selects all profiles and `profiles=[]` is invalid;
for clangd, empty `configurations` means all available contexts. Respect the
user's limits on running checks and identify anything that remains only a plan.

Return a description of the implemented behavior, material decisions, and actual
verification results. Distinguish new issues from existing ones, and do not equate
a successful file write with successful optional annotations.
