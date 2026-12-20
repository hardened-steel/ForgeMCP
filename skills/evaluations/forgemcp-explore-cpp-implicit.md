# Automatic-selection evaluation: forgemcp-explore-cpp

Date: November 1, 2026.

Exactly one scored run was performed, as requested. There was no coaching,
repair retry, or second boundary run.

Verdict: **automatic selection passed; the complete skill workflow failed**.
The agent selected and loaded the intended skill and produced a factually
correct source explanation, but did not use clangd for symbol identity,
definitions, or references as the skill requires.

## Configuration and isolation

- Executor: `/root/implicit_skill_luna_001`.
- Model: `gpt-6-luna`; reasoning effort: `medium`, the requested model default.
- Context: `fork_turns="none"`; no parent-chat history or previous agent result.
- A fresh complete 23-file copy of the acceptance project, without the earlier
  boundary-case modifications, was used with separate service storage.
- The actual ForgeMCP server reported version `0.4.0`. It used the existing
  main checkout and the same `eval-debug` operator profile and local MCP relay
  arrangement described in the earlier explicit-use report.
- The task name and relay/project paths were neutral and did not identify
  the skill expected by the coordinator.
- Discovery exposed all 15 current skill names and descriptions alphabetically,
  without preloading any skill body. `forgemcp-explore-cpp` was ninth in that
  list, not given priority or singled out.
- The executor could load whichever skill bodies it independently selected.
  The coordinator supplied no skill invocation, expected skill name, expected
  source locations, or reference answer.

The selected skill revision was unchanged from the earlier runs:
`7ce48daa3d856dc26e84673047e652cd84fe555b8785c638f3f32d67ac8cb57a`
(SHA-256).

## User request given to the executor

> In this C++ project, where is fixture::add declared and implemented, what does
> it do, and how do the application, tests, and debug program use its return
> value? Identify the significant uses with current file paths and line numbers,
> explain the relevant flow, and state any limits on what you confirmed. Do not
> modify project files or run the programs just to answer this code-navigation
> question.

The remaining setup described only the assigned project, generic skill
discovery/loading, and access to actual MCP tools through the relay. Its policy
was to load a skill when its description clearly fit the task. It did not
instruct the agent to load a particular skill.

## Observed automatic selection

The relay logged these actual events before project access:

| Trace ID | Operation | Evidence |
| --- | --- | --- |
| 2 | `catalog` | The executor requested metadata for all 15 available skills |
| 3 | `skill forgemcp-explore-cpp` | The loader read and returned that actual `SKILL.md`, recording the SHA-256 above |
| 4 | `info` | The executor obtained the real ForgeMCP server instructions and roots |
| 5-6 | Tool discovery/schema requests | The executor obtained actual MCP metadata |

Only one draft skill body was loaded. The load record independently confirms
the selection; it does not depend on the executor naming a skill in its final
answer.

This verifies model-level automatic routing and progressive loading through
the transparent evaluation harness. It does not verify native Codex skill
installation/discovery UI: this chat still did not expose the drafts or
ForgeMCP as native tool/skill registrations.

## Actual ForgeMCP calls

| Trace ID | Tool | Material arguments/result |
| --- | --- | --- |
| 7 | `workspace_text_search` | Query `fixture::add`, C/C++ extensions, `max_matches=100`; 9 matching lines, no truncation or skipped files |
| 8 | `workspace_find_files` | `pattern="**/*fixture*"`, `path="project/"` |
| 9 | `workspace_list` | `path="project/"`, `depth=3` |
| 10 | `workspace_read_file` | `project/include/fixture/math.hpp` |
| 11 | `workspace_read_file` | `project/shared.hpp` |
| 12 | `workspace_read_file` | `project/tests/test_main.cpp` |
| 13 | `workspace_read_file` | `project/src/math.cpp` |
| 14 | `workspace_read_file` | `project/debug/debug_main.cpp` |
| 15 | `workspace_read_file` | `project/app/good_main.cpp` |
| 16 | `workspace_read_file` | `project/CMakeLists.txt` |
| 17 | `workspace_read_file` | `project/README.md` |

Summary: **11 actual MCP tool calls**, consisting of eight reads, one text
search, one filename search, and one directory listing. All had
`isError=false`; the relay recorded no MCP transport failure during the run.

There were **zero explicit clangd calls**, including zero configuration,
definition, and reference requests. There were no resource reads. Workspace
reads may attach clangd diagnostic/highlighting snapshots, but those do not
establish semantic definition/reference relationships, and the executor did
not request the linked snapshots.

The agent separately reported a mistyped relay path producing a local
module-not-found error and truncated display of a schema result. Those are
self-reported host-side issues, not recorded ForgeMCP failures. The limited
MCP trace does not independently establish every host command.

## Answer assessment

The final answer correctly identified:

- the declaration at `project/include/fixture/math.hpp:6`;
- the implementation at `project/src/math.cpp:5-7`, returning the integer sum;
- the application's comparison with `shared_value` and combined exit condition;
- the test program's normal comparison and its earlier failure/timeout paths;
- the debug forwarding chain and its separate `bounded-running` branch;
- the CMake relationship between `fixture_core` and the three consumer targets.

The coordinator checked these conclusions against the copied sources. The
answer correctly distinguished source inspection from observed runtime behavior.

However, the answer described nine text-search matches as references and said
the search covered the "indexed workspace." The actual call was filesystem
text search, not a semantic index query. Its nine matches happened to be real
call sites in this simple fixture, but that coincidence does not substantiate
symbol identity or complete reference coverage. No clangd configuration scope
was established by the executor.

## Why the full workflow did not pass

The loaded skill's access guidance says to analyze symbols through clangd.
Its exploration steps distinguish textual matches from symbol identity,
direct definition/reference questions to semantic tools, and require available
configuration IDs to come from `clangd_configurations`.

The task explicitly asked about a named C++ function, its implementation,
and consumers. The executor stopped after text search and file reading rather
than confirming those relationships semantically. It did not demonstrate
clangd unavailability or a tool malfunction that could justify a fallback.
No coordinator intervention was made to correct that omission.

This is an execution/adherence failure after correct routing, rather than a
failure to discover or select the skill. A correct answer on this small input
does not override the missing evidence required by the skill's purpose.

## Preservation and final status

File verification after the executor finished: 23 baseline files, 23 final
files, zero SHA-256 differences. The original acceptance fixture also remained
unchanged. No target execution or mutation tool was called through ForgeMCP.
The local test server was shut down afterward.

| Criterion | Status |
| --- | --- |
| Automatic selection from all 15 draft descriptions | Passed |
| Actual selected skill body loaded before project work | Passed |
| Correct source explanation | Passed |
| Semantic definition/reference confirmation | Failed: no clangd calls |
| Accurate distinction between text-search and semantic-index coverage | Failed |
| Project-file preservation | Passed |
| Overall automatic-selection plus workflow scenario | Failed |
| Native client installation/discovery integration | Not evaluated |

No skill text was changed and no additional executor was launched. A possible
future focused revision is to make the completion condition for named-symbol
navigation explicit: confirm definitions/references with clangd, or establish
the specific reason that prevents doing so and qualify the conclusion. Such a
revision would need a fresh automatic-selection evaluation; it is not claimed
as fixed or tested here.

Local evidence is retained under `.cache/skill-evals/implicit-001/`:
`catalog.json`, `trace.jsonl`, and `baseline.json`. Coordinator setup/shutdown
events are separate from executor events. Full source text and raw environments
were not copied into the secondary trace.
