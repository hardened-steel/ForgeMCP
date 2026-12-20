---
name: forgemcp-check-configurations
description: Compare C/C++ builds, tests, and diagnostics across actually available ForgeMCP profiles, such as Debug and Release or different toolsets. Use to investigate configuration differences and check portability within the available environment.
---

# Comparing C/C++ configurations

Reproduce the same scenario in available configurations and connect the difference
to observed settings and results. Checking local profiles does not verify platforms
or compilers that are absent from the environment.

A C++ comparison is complete only with all three evidence tracks: effective
build settings, the requested build/test outcomes, and a semantic query in each
selected available clangd context. Start by establishing the analysis matrix;
do not stop after the source and test output explain the difference.

## Establish the actual matrix

1. Discover ForgeMCP tools and current schemas. Use ForgeMCP for supported
   operations; use an alternative only for an established exception involving
   unavailability, malfunction, or an unsupported operation, and explain it.
2. Get `cmake_profiles`, `toolsets_list`, and, when needed, `toolset_get` for
   selected toolsets. Read the CMake inputs and presets relevant to the task.
   Do not treat the name "Release" as proof of particular flags or a compiler.
3. Get `clangd_configurations` and match them to profile data and build directories.
   CMake profile names, toolset IDs, and clangd configuration IDs are different
   entities. A configuration ID involving a preset may contain its name.
   For a C++ behavior or compilation question, read the affected file and run
   a relevant `clangd_diagnostics`, hover, or reference query with the selected
   explicit IDs before proceeding to the build/test comparison. Retain each
   result's configuration group. If contexts are not ready, follow the readiness
   guidance below, then return to this step; report any unresolved context.
4. Build a table of combinations that actually exist. There is no tool for
   creating a temporary profile through arbitrary `cmake_build`/`cmake_configure`
   parameters; do not invent missing profiles, OS switching, or an automatic CI matrix.

Configure for all effective profiles starts in the background when the server
starts; MCP requests are available before it completes. An initial empty clangd
list does not yet prove a configuration is absent. For outdated/unconfirmed
inputs, call `cmake_configure` for selected profiles, then refresh analysis IDs.

## Compare the same scenario

- Capture the initial status and relevant diff through `git_status`/`git_diff`
  if Git is available. Do not switch branches or revert edits to obtain a baseline
  when the task does not require it.
- Choose a known target, test, or file that reproduces the difference. Obtain target
  names from build sources/documentation: there is no separate target-inspection tool.
- First localize the problem with the smallest set of profiles, then perform the
  appropriate configure → build → test sequence in other applicable profiles.
  `cmake_test.names` accepts exact CTest names, not regex.
- Check each result's `error` separately, retaining profile, preset and configuration.
  Call `process_get` only when that result has a non-null `process_id`. Start with
  a bounded excerpt and expand it as needed. Without an ID, check `error` for
  missing prerequisites.
- Relate the semantic results retained above to the build/test observations.
  Identical diagnostics or signatures do not prove identical runtime behavior.

For CMake, omission/null selects all profiles and `profiles=[]` is invalid.
For clangd, omission or `configurations=[]` selects all available contexts.
Do not automatically transfer one convention to the other.

## Explain the difference

Relate observations to compile definitions, header/library availability, language
standard, conditional compilation, optimization, and the actual build environment.
Read the surrounding code; a diagnostic message supports a hypothesis rather than
conclusively proving its cause.

When needed, compare runtime behavior through CTest or an appropriate debugger tool.
A direct `cmake_run_test` does not reproduce the preset environment or CTest
properties; do not use it to prove that two profiles have identical environments.

If the task includes a fix, make a narrow change through Workspace and repeat
the original scenario across the affected matrix. Keep diagnostic-only requests
read-only. Do not impose another toolchain installation or profile changes.
If running commands is prohibited, provide only the prepared plan.

## Result

Before finalizing, check that every compared C++ profile has an observed clangd
query result or an evidenced explanation of unavailable analysis. An unattempted
query is a missing check, not evidence that analysis was unavailable.

Return a table of "profile / actual configuration / configure / build / tests /
analysis", including the query and context IDs, the difference found, and
evidence for its cause. Distinguish confirmed facts from hypotheses; identify
unavailable combinations and skipped checks.
Successful local Debug/Release checks alone do not verify Windows/Linux or MSVC/GCC.
