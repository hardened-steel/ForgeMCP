---
name: forgemcp-debug-crash
description: "Reproduce a C/C++ program crash or unhandled exception under the ForgeMCP debugger and inspect the stop, stack, and values. Use for live reproduction; investigate an existing dump separately."
---

# Investigate a crash through live reproduction

Establish the observed failure location and the data that help explain it.
If the task is diagnostic only, finish with a reproducible report; source fixes
and changes to launch behavior must fall within the user's request.

## Choose a reproduction method

- Read the current ForgeMCP tool schemas and instructions. Perform file, process,
  build, analysis, and debugging operations through the ForgeMCP tools supporting them.
  Establish a specific unsupported operation or failure before using an alternative.
- Preserve the original executable, arguments, cwd, input data, and reproduction
  configuration. A nonzero test exit code or assertion does not yet establish the failure type.
- Choose an actual `toolset_id` and adapter through `debugger_adapters`.
  A missing adapter is a setup issue; a compiler error is a build issue.
- If necessary, build the relevant target through `cmake_build` after performing
  the preparation required by the current version. Debugging an existing binary
  does not require CMake or a compilation database.
- Prefer a new `debugger_launch` with `options.executable`, literal
  `arguments`, `cwd`, and `stop_on_entry=true` to configure stops before the failure.
  Specify all file inputs within `project/...` or `storage/...`.
- Use `debugger_attach` only for a specific PID relevant to the task when
  an already running program needs investigation. Do not replace attach with
  a new launch: the new process may lack the state that triggers the problem.

## Configure and retain the stop

1. Launch/attach returns `execution` and `snapshot`; retain `session_id` and
   call `debugger_wait(session_id, execution, timeout=...)`.
2. Read `snapshot.capabilities.exception_filters`. Select only advertised filters
   matching the situation through
   `debugger_exception_breakpoints(session_id, filters=...)`.
   Do not invent a universal `all` filter or treat every caught exception as a crash.
3. If there is no relevant exception filter, use an available runtime-fault stop
   or verified source/function breakpoints near the suspected code.
   Function breakpoints require the capability; source breakpoints use `line` from 1.
   Setting source/function breakpoints replaces the complete selected set.
4. From the stopped snapshot, construct
   `stop={"session_id": ..., "generation": inspection_generation}` and resume
   through `debugger_continue`. The new receipt requires a separate `debugger_wait`.
5. Distinguish `outcome=stopped` and its stop reason, `exited` with a confirmed exit code,
   `failed` with a session error, and `timeout`. An LLDB-DAP error does not prove a target crash.
   If the target exits without a captured stop, explicitly report the missing observations.

## Inspect the failure location

Before the first call to each inspection tool, read its complete current input
schema, including nested reference types; reuse that schema within the session.
If discovery output was truncated, request that tool's schema separately.
Inspection tools do not share one argument shape: a stack request needs a thread
reference and stop token, whereas scopes take a frame reference. Use this map
for the current surface, confirming it against the discovered schemas:

| Tool | Inputs besides optional timeout |
| --- | --- |
| `debugger_threads` | `session_id` |
| `debugger_stack` | `session_id`, `thread`, `stop`, optional `page` |
| `debugger_exception_info` | `session_id`, `thread`, `stop` |
| `debugger_scopes` | `session_id`, `frame` |
| `debugger_variables` | `session_id`, `reference`, optional `page` |

Frame and variable references already contain their stop generation. Scopes,
variables, and threads do not accept a separate `stop` argument; `variables`
is the output collection, not an input field. Copy the complete nested references
from results. After an argument-validation error, recheck the
specific schema and correct the request rather than guessing another shape.

1. Before further continue/step operations, retain the stop details and current generation.
   Through `debugger_threads`, obtain the actual `thread.reference` of the failing thread.
   Do not derive opaque handles from OS thread IDs.
2. Call `debugger_exception_info(session_id, thread, stop)` only when
   `capabilities.exception_info` permits it. Record the exception ID,
   description, and break mode; unavailable support does not prevent stack inspection.
3. Obtain a bounded `debugger_stack` page and find the first relevant project frame
   and its nearby callers. If the stack is truncated, read the next relevant page
   through `next_start`; do not present the current page as the entire stack.
4. Through `debugger_scopes` and `debugger_variables`, read relevant arguments,
   locals, and fields. Take nested `reference` values from results; do not reuse handles
   from another session or stop. An unavailable/optimized-out value is not zero.
5. If source-level data are insufficient, use `debugger_modules`, a small
   `debugger_read_memory`, or `debugger_disassemble` with the returned `memory`
   reference and explicit count when the corresponding capabilities are available.
   Report unavailable bytes as unavailable, without inventing an interpretation.
6. Read related source through Workspace and inspect definitions and types through
   available `clangd_*` tools. Source locations remain `unverified` against
   the binary. Rebuilding or editing files does not refresh a live debug session.

## Recovery and cleanup

- A wait timeout leaves the target running. If needed, use `debugger_pause`
  and wait on its execution; do not wait indefinitely for a failure.
- After an uncertain control call, first use `debugger_get` for the retained
  session. Request a bounded `process_get` excerpt only if necessary and
  the session has a non-null `adapter_process_id`.
  Do not repeat launch/continue/step before establishing the state.
- For a fix, obtain a new reproducible build and a new session.
  Check the original failure scenario and relevant tests if this falls within
  the task. One successful run does not prove a race has been eliminated.
- Closing your launch session through `debugger_close` terminates the target;
  closing an attach session detaches the debugger. Do not close unrelated sessions.
  Report `adapter_closed`, `target_outcome`, and any `error` separately.
- Arbitrary expressions, debugger console access, and memory/variable writes
  are unsupported. Do not bypass this through raw DAP/LLDB commands.

## Result

Provide the reproduction method, stop reason/exception, relevant stack excerpt,
and values. Present confirmed facts, the likely cause, and missing data.
State whether a fix was made, how the original failure was checked, and how the session ended.
