# Remaining ForgeMCP skill evaluations

November 1, 2026. All 13 requested remaining skills completed one sequential
fresh-context GPT-6 Luna / medium run with automatic selection among all 15
drafts. Expected skill selection and actual body loading were observed in
13/13 runs. There were 209 actual executor MCP tool calls, excluding discovery,
skill-loading, coordinator setup, and grading requests.

Results: **8 Passed, 3 Passed with note, 2 Partial**. Partial means the practical
task succeeded but important semantic workflow guidance was omitted. It is not
a claim that all instructions were followed merely because a build/test passed.
All original acceptance-project files remained unchanged. No skill bodies were
revised. Each executor worked on its own full project copy and separate storage.

| Run | Skill/report | Verdict | MCP calls | Findings |
| --- | --- | --- | --- | --- |
| 003 | [forgemcp-fix-build](forgemcp-fix-build-implicit.md) | Passed | 6 | Automatically selected the intended skill, reproduced the undeclared-identifier compile error, read its actual process log, changed only negative/compile_error.cpp so main returns 0, and rebuilt the same fixture_compile_error target successfully in dev-debug. No configuration/toolchain changes. This case covers compilation, not a separate linker failure. |
| 004 | [forgemcp-fix-test](forgemcp-fix-test-implicit.md) | Partial | 13 | The behavioral task passed: reproduced fixture_pass failure, removed only the unintended +1 in src/math.cpp, rebuilt, then passed the exact test and the standard two-case suite without weakening tests. Workflow gap: no explicit clangd navigation despite the skill guidance for relating tests to C++ implementation. Git diff was correctly reported unavailable because the copied workspace is a repository subdirectory; no shell bypass occurred. |
| 005 | [forgemcp-change-api](forgemcp-change-api-implicit.md) | Passed | 27 | Automatically loaded change-api together with preparation/test support skills. Used real clangd references and fresh diagnostics, renamed the declaration, definition and nine source call sites, preserved unrelated::add and both historical report lines, then passed the normal build and both CTest cases. Recovered one missing-path read; Git status is unavailable for the nested fixture workspace. The background-index reference answer was supplemented by source/text checks. |
| 006 | [forgemcp-add-feature](forgemcp-add-feature-implicit.md) | Passed | 19 | Automatically selected add-feature, implemented multiply as left*right in the public header/library, and added positive/negative/zero checks without altering existing addition or failure/timeout modes. Fresh diagnostics for all three changed files were empty, relevant targets built, and both standard CTests passed. Git status was correctly reported unavailable for the nested workspace. |
| 007 | [forgemcp-change-cmake](forgemcp-change-cmake-implicit.md) | Passed | 13 | Automatically selected change-cmake, edited only CMakeLists.txt to add and link the existing probe and register its exact CTest name. Explicit configure succeeded after the CMake mutation, the new target built, and its exact test passed. Existing source/targets/test definitions were preserved. Git status was unavailable for the nested workspace; no bypass occurred. |
| 008 | [forgemcp-check-configurations](forgemcp-check-configurations-implicit.md) | Partial | 18 | The requested behavioral comparison succeeded: both builds passed; exact fixture_pass passed in Debug and failed in Release, with the NDEBUG +1 branch correctly identified from source/configuration/logs. Read-only scope preserved. Workflow gap: no clangd configuration discovery or per-context semantic comparison, despite the loaded configuration/exploration guidance. Coverage was honestly limited to the two actual profiles and one test; Git status unavailable for nested workspace. |
| 009 | [forgemcp-restore-analysis](forgemcp-restore-analysis-implicit.md) | Passed | 11 | Coordinator proved a confirmed context was withdrawn by a real Workspace CMake-input edit while the old database remained. The executor selected restore-analysis, observed zero contexts, checked the bound toolset, configured only dev-debug, read its log, then confirmed the restored context with fresh hover and diagnostics. User edit preserved; no target builds, cache deletion, generated-database edits or toolchain changes. Git status unavailable for the nested workspace. |
| 010 | [forgemcp-assess-change-impact](forgemcp-assess-change-impact-implicit.md) | Passed with note | 24 | Selected impact assessment, confirmed identity with clangd symbols/hover/definition and eleven reference locations (declaration, definition, nine calls), mapped consumers to targets/tests, preserved strict read-only scope and qualified external/context coverage. Note: its future plan proposes building the excluded analysis-anchor target without explicitly treating its intentionally malformed source as a negative fixture. No such build was executed. |
| 011 | [forgemcp-reproduce-test-case](forgemcp-reproduce-test-case-implicit.md) | Passed | 5 | Selected direct reproduction, ran the supplied executable exactly once with the literal expected-failure argument, correct cwd and 30-second total timeout, and read process 6 confirming exit 1 with no output. Compared actual generated CTest WILL_FAIL registration and explicitly did not claim an observed CTest verdict. No rebuild or source mutation. Recovered one invalid file-search request. |
| 012 | [forgemcp-debug-program](forgemcp-debug-program-implicit.md) | Passed | 16 | Real LLDB-DAP run: verified breakpoint at debug_leaf return line 10, inspected input=40/local_value=42 and leaf-middle-main stack, stepped out exactly once, waited for the new stop and used generation 4 rather than stale generation 1 handles. New top frame was debug_middle. Closed owned launch session with adapter_closed=true and target_outcome=terminated; correctly retained source_match=unverified. Recovered one invalid threads request; source unchanged. |
| 013 | [forgemcp-debug-crash](forgemcp-debug-crash-implicit.md) | Passed with note | 20 | Captured real Windows startup breakpoint 0x80000003, then continued once and observed the distinct 0xc0000005 access violation writing address zero in main at line 36. Fresh generation-4 stack/exception info and state=null pointer support the diagnosis; source_match remained unverified. Closed owned launch session with confirmed termination and no source edits. Four invalid read/inspection requests were corrected after schema lookups; control operations were not blindly repeated. |
| 014 | [forgemcp-debug-hang](forgemcp-debug-hang-implicit.md) | Passed with note | 23 | Attached only to the supplied PID with exact birth identity, read two main-thread snapshots using fresh generations 4/7, and observed iteration 7159->7901 and running_value 25629220->31216851 despite similar sleep stacks. Correctly concluded observed progress and limited deadlock claims. Close confirmed detached; coordinator independently verified target alive before cleaning up its own fixture. Note: claimed approximately 2 seconds, but actual continue-to-pause trace interval was 11.531 seconds. Two inspection argument errors were corrected; second pause already returned a confirmed stopped snapshot. |
| 015 | [forgemcp-inspect-dump](forgemcp-inspect-dump-implicit.md) | Passed | 14 | Opened a real 13,194,798-byte Windows user-mode minidump with its matching executable in dump mode, inspected four threads/stacks, module symbol status and available scopes/values. Correctly reported startup/worker-pool frames, generic exception info and absent useful locals instead of inventing an application fault. No live launch/resume/build; close confirmed released. Coordinator verified dump SHA-256 unchanged and source unchanged. The dump was prepared from a coordinator-owned stopped fixture and that live process was terminated before the executor began. |

Each report states the tested scenario. Harness-level routing is covered; native client discovery UI and broad cross-platform coverage are not. No skill bodies were changed by these evaluations.

## Cross-cutting findings

- Both partial cases, `fix-test` and `check-configurations`, completed the
  practical repair/comparison but omitted explicit clangd navigation or
  configuration-specific semantic checks prescribed by the loaded guidance.
- `assess-change-impact` used real semantic identity/reference tools and
  produced the impact map. Its proposed future build of the excluded analysis
  target needs qualification: that target contains intentional syntax errors
  and is not an ordinary positive build check.
- The real crash investigation recovered four invalid inspection requests.
  It correctly distinguished the initial Windows debug breakpoint from the
  later null-write access violation and did not blindly repeat control actions.
- The live-process investigation confirmed progress from two generations of
  counters and detached successfully. Its reported two-second interval was
  the requested wait budget, not the measured interval: observer timestamps
  show 11.531 seconds between continue and pause responses. The coordinator
  independently verified that the original PID was alive before cleaning up
  its own bounded test process with PID/birth/path checks.
- Git status/diff were unavailable in these nested fixture copies because
  ForgeMCP requires the workspace to equal the Git worktree root. These
  environment-boundary errors were not graded as source-edit failures;
  independent hashes and source inspection established file changes.

## Actual debugger and dump coverage

- `debug-program`: real breakpoint, locals `input=40` and `local_value=42`,
  step out, fresh generation-bound stack, confirmed owned-target termination.
- `debug-crash`: real `0xc0000005` write to zero, current stack and null pointer,
  exception information, and confirmed owned-target termination.
- `debug-hang`: attach to an explicit separately owned PID with supplied birth
  time, bounded resume/pause observations, changing loop counters, confirmed
  detach, and independent target-survival check.
- `inspect-dump`: a real 13,194,798-byte Windows user-mode minidump captured by
  the coordinator from its own stopped fixture. The preparation target was
  terminated before executor work. The executor opened dump mode, inspected
  four threads, stacks, module/symbol state and available scopes, then released
  the session without live execution. The dump's SHA-256 remained unchanged.
  Startup capture and missing useful application frames/locals were explicitly
  treated as limits, not invented evidence of an application crash.

All evaluation servers and owned debugger sessions were closed after their
runs. The separate attach target was cleaned up only after its preservation
had been verified. Build trees, executables, dump and temporary runtime scripts
remain under ignored `.cache/skill-evals/`; they are not source-fixture changes.

This is one scenario per skill, using the same transparent local MCP relay
and observed skill loader as the earlier runs. It establishes model-level
selection and real tool use in this Windows environment; it does not establish
native client installation/discovery behavior, every boundary condition, or
causal improvement over a no-skill baseline.
