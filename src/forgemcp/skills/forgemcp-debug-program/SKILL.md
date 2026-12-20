---
name: forgemcp-debug-program
description: "Launch a C/C++ program through ForgeMCP, set breakpoints, step through code, and inspect state. Use for live source-level debugging; use a postmortem workflow for an existing dump."
---

# Source-level program debugging

Collect observations about a specific program's execution: where it stopped,
which path it took, and the values of relevant variables.
An investigation request does not by itself require source changes.

## Tool selection and preparation

- Discover the current ForgeMCP tools and read their schemas and server instructions.
  Use ForgeMCP for supported operations. Establish that a specific tool is unavailable
  or lacks the required capability before choosing an alternative.
- Call `debugger_adapters`; choose a returned `adapter` and `toolset_id`.
  Having GDB or `cppvsdbg` in a toolset does not mean that adapter is implemented.
- Establish the executable, literal arguments, working directory, and location of interest.
  Find and read files through `workspace_find_files`, `workspace_read_file`, and
  `workspace_text_search`; inspect symbols through available `clangd_*` tools.
- The debugger does not build the program and does not require CMake or a compilation database.
  If a build is necessary and within the task, use the current CMake profiles.
  Do not claim that the loaded binary matches the source without supporting evidence.
- Pass the executable and cwd as existing `project/...` or `storage/...` paths.
  Add `source_mappings` and `symbol_directories` only for established debug-information
  paths; do not guess them.

## Launch and breakpoints

1. Call `debugger_launch(toolset_id, options, initial=...)`.
   `options` contains `executable`, `arguments`, `cwd`, and, when necessary,
   literal `environment` overrides. Arguments are not interpreted by a shell.
   `stop_on_entry` defaults to true.
2. If the stopping location is known before launch, populate `initial.sources` with
   `{"source": "project/...", "points": [{"line": N}]}` entries. Lines start at 1.
   Conditions, logpoints, and arbitrary expressions are unsupported by this model.
3. Retain `execution` and `snapshot.session_id` from the receipt. Pass them to
   `debugger_wait(session_id, execution, timeout=...)` with a finite wait.
   Handle `outcome`: `stopped`, `exited`, `closed`, `failed`, or `timeout`.
4. For subsequent breakpoints, use `debugger_breakpoints(session_id, source,
   points)`. It replaces the entire set for the selected source; pass the complete
   desired set. Check `verified`, the actual `line`, and `message` in the result.
   Use `debugger_function_breakpoints` only with the corresponding capability;
   it also replaces the entire set, and function names are literal strings.

## Inspect a stop

1. Take `session_id` and `inspection_generation` from the same current snapshot;
   construct `stop={"session_id": ..., "generation": ...}`.
   Use `debugger_get` to read the latest retained state.
2. Obtain `debugger_threads`. Select the returned `reference` for the relevant thread,
   matching it against the stop details; do not construct a handle from a PID or OS thread ID.
   Account for `target_state=partially_stopped` and `all_threads_stopped=false`.
3. Call `debugger_stack(session_id, thread, stop, page=...)`, then
   `debugger_scopes(session_id, frame)` for the selected `frame.reference`.
   Through `debugger_variables(session_id, reference, page=...)`, expand the relevant
   locals/arguments and only nested fields that address the question.
4. Read bounded stack and variable pages; use `next_start`.
   Pagination uses `start` from 0 and `count` from 1 to 1000 if the current schema is unchanged.
   Do not expand all objects or expensive scopes without a reason.
5. To step, call `debugger_step(session_id, thread, stop, kind)` with
   `kind=over`, `into`, or `out`; to continue, call `debugger_continue` with the stop.
   Wait using the new `execution`. After execution resumes, previous frame,
   variable, and memory references are invalid: obtain a new stop and handles.

## Uncertain outcomes and cleanup

- A `debugger_wait` timeout does not stop the program. To intentionally stop
  a running target, use `debugger_pause`, followed by `debugger_wait`.
- If a control call fails or times out, first read `debugger_get` for the
  retained session. Request details through `process_get` only when needed
  and a non-null `adapter_process_id` is available.
  Do not blindly repeat launch/step/continue: the action may have taken effect.
- Source in a stack location is marked `source_match=unverified`. Read an external
  `root/...` location only through the required Workspace confirmation.
- There is no debugger console, evaluation, variable/memory writing, or terminal input.
  Do not substitute arbitrary DAP/LLDB commands or a shell.
- Close a session created for this task through `debugger_close` unless it needs
  to remain available for further work. This terminates the program it launched.
  For an existing user session, align the action with the task's purpose.
  Assess `adapter_closed`, `target_outcome`, and `error` separately.

## Result

Identify the executable and arguments, observed stops, execution path, relevant
values, and symbol limitations. Report `session_id`, the final state, and whether
the program remains running. Separate observations from hypotheses explaining them.
