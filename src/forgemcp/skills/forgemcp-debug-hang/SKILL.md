---
name: forgemcp-debug-hang
description: "Investigate a C/C++ program hang or lack of progress through ForgeMCP attach/pause, threads, and stacks. Use for a specific local process or bounded reproduction, without promising automatic deadlock detection."
---

# Investigate a hang or lack of progress

Collect observations about thread locations and whether their state changes.
Waiting, lengthy computation, a busy loop, and deadlock require different
evidence; one thread's unchanged stack does not by itself prove a deadlock.

Establish progress from changing runtime observations. Loop structure in the
source and repeated sleeping stacks describe possible behavior; they do not
show that an iteration or other application work actually advanced.

## Establish the target and investigation limit

- Use current schemas/server instructions and supported ForgeMCP operations.
  Establish attach availability through `debugger_adapters` and the actual result,
  rather than the presence of another debugger's executable in a toolset.
- Establish a specific PID, symptom, expected sign of progress, and acceptable
  observation duration. If the PID is unknown from the request, clarify it;
  `processes_overview` lists ForgeMCP processes, not all OS processes.
- Attach and pause temporarily affect execution. Select only the process relevant
  to the task; do not try unrelated PIDs.
- If a reliable birth time is known, pass `options.expected_started_at`
  with `options.pid`. Do not substitute the current time for the creation time.
- For a reproducible case, `debugger_launch` of the specific executable with
  the original arguments/cwd is appropriate; a new launch does not replace the original PID's state.
  Choose a finite observation budget in advance, such as two snapshots separated
  by an interval of execution if that is enough to answer the user's question.

## Attach and obtain a stop

1. Obtain `toolset_id` and `adapter` through `debugger_adapters`.
2. For an existing target, call `debugger_attach(toolset_id, options=...)`,
   where `pid` is required, `executable`, if provided, is a managed path,
   and `stop_on_entry` defaults to true. Specify `source_mappings` and
   `symbol_directories` only when established as necessary, within project/storage.
3. Retain `execution` and `snapshot.session_id`; wait for an observation through
   `debugger_wait(session_id, execution, timeout=...)`.
4. If the program remains running and needs to stop, call
   `debugger_pause(session_id)` and `debugger_wait` with the new execution.
   A wait timeout does not imply a pause and does not terminate the program.
5. Through `debugger_get`, inspect `phase`, `target_state`, `status`, and
   `inspection_generation`. `partially_stopped` and `all_threads_stopped=false`
   limit snapshot consistency; do not claim that all threads are stopped.

## Collect useful data

Before the first call to each inspection tool, read its complete current input
schema, including nested reference types; reuse that schema within the session.
If discovery output was truncated, request that tool's schema separately.
Do not transfer one tool's arguments to another: threads, stack, scopes, and
variables have different inputs. Use this map for the current surface, confirming
it against the discovered schemas:

| Tool | Inputs besides optional timeout |
| --- | --- |
| `debugger_threads` | `session_id` |
| `debugger_stack` | `session_id`, `thread`, `stop`, optional `page` |
| `debugger_scopes` | `session_id`, `frame` |
| `debugger_variables` | `session_id`, `reference`, optional `page` |

Frame and variable references already contain their stop generation. Scopes,
variables, and threads do not accept a separate `stop` argument; `variables`
is the output collection, not an input field. Copy complete references from results.
After an argument-validation error, recheck the specific schema and correct the
request rather than guessing another shape.

1. Call `debugger_threads`; use the returned opaque `reference` values.
   Note `truncated` if the thread list is incomplete.
2. From the same snapshot, construct
   `stop={"session_id": ..., "generation": inspection_generation}`.
   For relevant threads, read `debugger_stack(session_id, thread, stop,
   page=...)` in bounded windows and follow `next_start` when necessary.
3. Compare thread frames: mutex/condition-variable waits, system input,
   sleep, a repeated computation region, or waiting for another thread.
   Distinguish a function name from confirmation of a specific wait object.
4. Through `debugger_scopes` and `debugger_variables`, read only data that help
   connect stacks to a resource or progress condition. Do not expand every object
   or expensive scope without a reason.
   When assessing progress, identify an application counter or condition in a
   relevant project frame and retrieve its values at both stops. Reacquire
   frame/scope references after resume. If values cannot be inspected, obtain
   the actual unavailable/error result and report that evidence gap; do not
   substitute the source's expected loop behavior for observed advancement.
5. When the corresponding capability is available, `debugger_modules` helps
   establish symbol availability. Read source through Workspace; clarify definitions
   and types through available clangd tools. Source matching against the binary
   is not automatic, and optimized-out values may be unavailable.

## Compare observations when needed

- Continue only when it serves the investigation. Call `debugger_continue`
  with the current stop token, retain the new execution, and allow the target
  a bounded interval to run through `debugger_wait`.
- If no stop arrives, use `debugger_pause` after the timeout and wait on its
  execution. Obtain a new generation, threads, frames, and scopes.
  All previous frame/variable/memory handles are invalid after resume.
- Compare specific frames and available counters/conditions. Several unchanged
  stacks indicate a lack of observed progress; they do not independently prove
  a deadlock or mutex ownership.
  A progress conclusion needs an observed change. If only unchanged waiting
  stacks were collected, leave progress unresolved instead of declaring that
  the program is following its loop. Available progress values are part of
  this check, not optional detail to omit once a sleep function is identified.
- A wait timeout is a budget for that request, not a measured sampling interval.
  Report elapsed time only from actual timestamps or elapsed-time evidence,
  distinguishing target execution time from wall time between observations;
  wall time also includes paused inspection and tool overhead. If no measurement
  is available, state that the interval was not measured rather than using the
  timeout as its duration or deriving a progress rate from it.
- Stop at the selected budget or when there is a sufficient explanation.
  Do not create endless polling or automatically resume the target after every response.

## Cleanup and limitations

- After an uncertain attach/pause/continue result, use `debugger_get` if
  a session ID was returned. Request a log through `process_get` only if
  needed and a non-null `adapter_process_id` is available.
  A wait result and the target's actual state are separate observations.
- Close an attach session created for diagnosis through `debugger_close`
  to detach from the external target. Do not terminate its process instead.
  For a launch session, the same close terminates the launched target.
- Inspect `adapter_closed`, `target_outcome`, and `error`: a closed adapter
  does not confirm the process outcome when `target_outcome=unknown`.
  A closed session's snapshot may retain its last stop; it does not independently
  establish whether the detached process is now running or stopped. Report the
  confirmed detach separately from any unobserved post-detach execution state.
- Do not replace unavailable lock graphs, profiling, or CPU counters with invented
  debugger tools. Console/evaluation/memory writes and remote/kernel debugging are unavailable.

## Result

Provide the PID, session mode, relevant stacks, and differences between observations.
Identify the most likely kind of waiting and the evidence for and against that hypothesis.
State the limits of the conclusion, the next useful experiment, and the target state after detach.
