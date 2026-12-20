---
name: forgemcp-change-api
description: Change the name, signature, or contract of an existing C/C++ API through ForgeMCP, finding consumers and checking compatibility. Use when implementing the change; keep impact-only assessments read-only.
---

# Changing a C/C++ API

Change the selected API and its consumers within the task's scope. First establish
the symbol's identity and the nature of the change; a matching name is insufficient.

## Tools and scope

- Discover the current ForgeMCP tools, their schemas, and server instructions.
  Their current contract takes precedence over the names listed here.
- Use ForgeMCP for supported project, Git, build, and analysis operations. Switch
  to an alternative only for an established exception: an unsupported operation,
  unavailability, or malfunction; explain the reason.
- Use `project/...` and `storage/...`. External `root/...` paths may appear as
  symbol locations; explicit reads require elicitation, and writes are forbidden.
- If Git is available, `git_status` and `git_diff` help distinguish the user's
  existing edits from new ones. Do not add commits, staging, restore, or stash
  to the task.

## Find the symbol and its consumers

1. Read the declaration, implementation, and nearest tests through Workspace.
   When needed, find candidates with `clangd_workspace_symbols` and select the
   correct namespace, class, and overload with `clangd_hover` and `clangd_definition`.
2. Get `clangd_configurations`. The new version configures in the background at
   startup, so an initial empty list does not yet explain the cause. For unconfirmed
   or outdated inputs, use `cmake_profiles` and `cmake_configure` for the selected
   profiles; then discover configuration IDs again.
3. Find references with `clangd_references`, including the declaration when needed.
   Compare the relevant available configurations and retain their IDs in conclusions.
   Empty `configurations` means all available contexts.
4. Separately run a narrow `workspace_text_search` for macros, string-based names,
   documentation, and configuration. A text match does not prove a connection to the API.
5. Determine whether the change affects only the name, invocation, ownership,
   lifetime, or behavior. Account for public headers and known external consumers;
   do not promise compatibility based solely on the local project index.

clangd positions use one-based `line` and zero-based `character` in Unicode code
points. Use the current text and recalculate coordinates after edits.

## Make the change

- ForgeMCP's clangd tools perform analysis: do not invent `rename`,
  `workspace/applyEdit`, or automatic refactoring.
- Edit the declaration, definition, and confirmed call sites through
  `workspace_edit_file` with unique `old_text`. Do not replace every same-named
  symbol in the project. If a replacement is ambiguous, read the context and refine it.
- Create new files through `workspace_write_file`, first creating missing parent
  directories. Do not overwrite other people's changes.
- If the source list or CMake inputs change, configure before further semantic
  analysis. An ordinary C++ edit alone does not require configure while contexts
  remain current.
- A successful write and a failure of supplementary clangd annotations are
  separate outcomes: check the file's state before repeating a mutation.

## Verification and result

Check fresh diagnostics for affected files, build known affected targets through
`cmake_build`, and run related tests through `cmake_test`. The latter accepts
exact `names`, not regular expressions. Extend final coverage to applicable
available profiles and explicitly identify unverified ones. If the user limits
builds or checks, respect that limit and list the remaining plan.

CMake profiles are selected by name; clangd configurations use IDs from discovery.
Do not treat them as interchangeable. For CMake, omission/null means all profiles;
`profiles=[]` is invalid. Check each result's `error`. Call `process_get` only
when that result has a non-null `process_id`. Without an ID, identify the
unmet prerequisite from `error`.

Report the new contract, updated consumers, compatibility decisions, and checks
actually performed. Empty references or absent diagnostics do not prove that the
update is complete: the background index, macros, and external clients limit the
conclusion.
