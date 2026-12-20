---
name: forgemcp-change-cmake
description: Change CMake targets, dependencies, sources, test registration, or presets in an existing C/C++ project through ForgeMCP. Use when changing build configuration, rather than merely rerunning a build.
---

# Changing a CMake project

Change the project configuration and verify it through operator-selected profiles.
Distinguish project data, ForgeMCP operator settings, and generated artifacts.

## Find the active configuration

1. Discover current ForgeMCP tools, schemas, and instructions. Use them for all
   supported operations. Use an alternative only for an established unsupported
   operation, unavailability, or malfunction, explaining the reason.
2. Get `cmake_profiles`; when necessary, inspect the toolset through `toolsets_list`
   and `toolset_get`. Retain each selected profile's name, mode, toolset_id,
   configuration, build_directory, and configure/build/test presets.
3. Read the relevant `CMakeLists.txt`, included `.cmake` files, presets, and tests
   through Workspace. Search with `workspace_find_files` and a narrow
   `workspace_text_search`; do not edit `CMakeCache.txt`, File API replies, or
   `compile_commands.json` in place of their source configuration.
4. If Git is available, use `git_status` and `git_diff` to identify existing changes.
   Do not add commits, staging, restore, or stash without a corresponding task.

Profiles are created by server startup settings; `cmake_configure` does not accept
arbitrary cache definitions, a compiler, or a generator. CMake/presets may be
changed within the task, while changing an operator profile requires an appropriate
configuration method and cannot be achieved through an invented tool argument.

## Design the specific change

- Establish the target and setting scope: `PRIVATE`/`PUBLIC`/`INTERFACE`, its
  relationship to a library/executable, header consumers, and test registration site.
- Derive existing targets from source files and documentation. The current
  ForgeMCP does not provide a separate project/target-inspection tool.
- For presets, account for CMake itself resolving inheritance, macros, conditions,
  and includes. ForgeMCP does not automatically infer a configure preset's matching
  build/test presets; use explicitly configured selections.
- Do not change the generator or compiler to work around a missing dependency.
  When a manual profile's generator changes, configure removes and recreates the
  build directory; this is a material part of that change, not a routine way to
  "clean" the project.

## Edit and apply

Edit source files through `workspace_edit_file` with unique `old_text`, and create
new files through `workspace_write_file` after creating parent directories. Use
`project/...` and `storage/...`; external `root/...` locations do not allow writes,
and explicit reads require elicitation. Preserve unrelated user edits.

Changes to known CMake inputs withdraw corresponding clangd contexts. Structural
changes involving dependent globs may withdraw them conservatively. Call
`cmake_configure` for affected profiles after editing. Background startup configure
does not replace applying a change made later.

Check each profile or preset's `error` independently. On failure, read the log
with `process_get` only if that result has a non-null `process_id`. Without an
ID, use `error` to identify the missing prerequisite, such as an unavailable
toolset. Correct the confirmed cause before considering build tree cleanup.

A native preset must have a known managed build directory and a compilation
database to provide a clangd context. ForgeMCP does not guess `binaryDir` from
command output. Successful configure without a clangd context does not mean
build configuration failed.

## Verification and result

Build the changed target and its relevant consumers through `cmake_build`, then
run related `cmake_test` checks. For an added test, select its exact `names`;
check applicable available profiles after local investigation. Get
`clangd_configurations` again and check the relevant C/C++ file if the task affects
semantic analysis.

Profile names and configuration IDs are not interchangeable. For CMake,
omission/null selects all profiles and `profiles=[]` is an error; clangd
`configurations=[]` selects all available contexts. If the user limits running
checks, preserve the changes and describe the unperformed part of the plan.

Report the build graph/settings change, selected profiles, configure/build/test
outcomes, and analysis limits. Do not include generated files and build artifacts
in source changes.
