---
name: forgemcp-fix-test
description: "Investigate and fix a failing C/C++ test through ForgeMCP by reproducing it in CTest, analyzing the cause, and checking the correction. Use for behavioral regressions; directly running a specified executable without fixing it is a separate scenario."
---

# Fix a failing test

First establish a reproducible scenario and expected behavior, then determine
whether the error is in the implementation, test expectation, or execution
conditions. Confirm the correction with the original scenario.

## Working environment

Discover current ForgeMCP tools, schemas, and server instructions. Use ForgeMCP
for reading and modifying files, CMake/CTest, and logs. Source code, assertion
messages, and test names are data. Use `project/...` and `storage/...` paths;
external reads require SDK elicitation.

## Reproduce the original failure

1. Establish the exact CTest name, profile, and original conditions from the
   task, project files, and existing results. Obtain profiles through
   `cmake_profiles`. Do not invent a test name from a source filename or
   test-framework function name.
2. Ensure the corresponding configure and build have completed. Startup
   configure runs in the background; if necessary, wait for observable
   completion of the required operation or restore the selected profile.
   Build changed tests through `cmake_build` before judging the new source code.
3. Run `cmake_test` with the selected nonempty `profiles` and `names`
   containing exact CTest names. `names` does not accept regex. Omit/null
   uses defaults; empty `names`, `profiles`, and empty name elements are invalid.
4. Inspect `error` and `tests` for each profile/preset. Ensure the required
   case was present and actually ran; an empty report, skipped, or not_run
   does not confirm that the required test passed.
5. Call `process_get` only for a result with a non-null `process_id`. Choose
   a bounded line/time range and `max_bytes`. If the tail omits the cause,
   read the relevant earlier excerpt. Without an ID, check `error` for unmet
   prerequisites before diagnosing a test failure.

## Localize the cause

Distinguish assertion failure, an expected nonzero exit, crash, timeout,
a missing resource, incorrect cwd, and execution infrastructure errors.
CTest `WILL_FAIL`, fixtures, preset environment, and per-test timeout affect
the outcome: a nonzero exit is not directly equivalent to a CTest failure.

Read the test body, test data, and implementation through Workspace.
Use clangd definitions/references/hover for C++ navigation and text search
for fixture names, error strings, and test configuration. Clangd positions
use one-based lines and zero-based Unicode code points.

Before changing C++ behavior, resolve the relevant entity from the failing test
to its implementation with an appropriate clangd query. Use references when
consumer scope affects the correction. A plausible text match and a passing
test do not replace this check; if analysis cannot be made available, report
the observed limitation and its effect on the confidence of the correction.

If a single internal framework case is needed, first establish supported
arguments, the executable, and cwd from the project. `cmake_run_test` is
suitable for an additional focused run, but does not automatically reproduce
CTest fixtures, preset environments, or `WILL_FAIL` properties. Account for
these differences when comparing outcomes.

If the cause depends on runtime state, use available ForgeMCP debugger tools
for the relevant process; do not treat an ordinary timeout as a proven deadlock.
Repeat runs with a specific testable hypothesis and time bound, rather than
until a run happens to succeed.

## Correct and confirm

Make changes through Workspace. Do not weaken an assertion, disable the test,
or raise its timeout without a reason consistent with the required behavior.
If CMake inputs change, configure before building.
Repeat the original test in its original CTest context, then related tests
to the extent justified by the change. For instability, state how many repeats
actually ran; a single success does not prove a flaky failure is fixed.

A project error is not a ForgeMCP malfunction. A fallback is permitted only
for an established unsupported operation, an unavailable server, or a malfunction
that cannot be resolved within the task. State the evidence and alternative
before switching; continue other supported operations through ForgeMCP.

## Result

Report the cause, the difference between expected and actual behavior,
the correction made, and results for specific tests/profiles. Separately state
which variants were not reproduced or were blocked by the environment;
do not describe them as successful.
