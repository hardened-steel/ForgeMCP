# Automatic-selection evaluation: forgemcp-restore-analysis

Date: November 1, 2026.

Verdict: **Passed**.

Coordinator proved a confirmed context was withdrawn by a real Workspace CMake-input edit while the old database remained. The executor selected restore-analysis, observed zero contexts, checked the bound toolset, configured only dev-debug, read its log, then confirmed the restored context with fresh hover and diagnostics. User edit preserved; no target builds, cache deletion, generated-database edits or toolchain changes. Git status unavailable for the nested workspace.

## Conditions

One fresh executor, GPT-6 Luna (`gpt-6-luna`), default-equivalent `medium` reasoning, `fork_turns="none"`. The executor independently chose among all 15 equally presented draft descriptions; no expected skill name or body was provided in the user request. It received a full isolated acceptance-project copy and a real ForgeMCP server, using a local CLI-to-stdio MCP relay. No coordinator coaching or second executor retry was performed.

This is model-level automatic routing and actual MCP execution through the harness; native client skill registration/discovery UI is outside this evaluation. Source/expected-answer material and earlier reports were excluded from the executor assignment.

## User request

> Semantic analysis stopped being available after a CMakeLists.txt edit. Restore analysis for project/src/math.cpp using the current development profile, preserve the user CMake edit, and confirm a fresh semantic query. Do not delete build trees, rewrite generated compilation databases, change toolchains, or build/run target programs.

## Actual skill loads

- `forgemcp-restore-analysis`, load event 5, SHA-256 `3a05120ac705c56600d3fdfec444d84d4ebd506d851cea64d754fe323019d896`.

## Actual MCP calls

11 executor tool calls. Discovery and selected-body loads are counted separately.

| Trace ID | Tool | Arguments (source text omitted) | Protocol result |
| --- | --- | --- | --- |
| 9 | `clangd_configurations` | `{}` | Valid response |
| 10 | `cmake_profiles` | `{}` | Valid response |
| 11 | `toolset_get` | `{"toolset_id":"visual-studio-6eaa72dd"}` | Valid response |
| 12 | `workspace_read_file` | `{"path":"project/CMakeLists.txt"}` | Valid response |
| 13 | `git_status` | `{}` | MCP error |
| 14 | `cmake_configure` | `{"profiles":["dev-debug"]}` | Valid response |
| 15 | `process_get` | `{"process_id":18}` | Valid response |
| 16 | `clangd_configurations` | `{}` | Valid response |
| 17 | `workspace_read_file` | `{"path":"project/src/math.cpp"}` | Valid response |
| 18 | `clangd_hover` | `{"path":"project/src/math.cpp","position":{"line":5,"character":5},"configurations":["dev-debug"]}` | Valid response |
| 19 | `clangd_diagnostics` | `{"path":"project/src/math.cpp","configurations":["dev-debug"]}` | Valid response |

A valid MCP response can contain an expected project-level error; the verdict above is based on task outcomes, not solely on the protocol error flag. The observer trace retains structured result summaries; full source/transcript/environment data are not copied into it.

## File and scope checks

- Changed baseline files: none.
- Added project files: none.
- Original acceptance fixture hash changes: 0.
- Protocol/transport errors observed among executor calls: 1.
- Temporary evidence: `.cache/skill-evals/implicit-009/trace.jsonl`, `baseline.json`, `original-copy.json`, `review.json`, and generated artifacts.

Only this scenario was evaluated; no general completeness or no-skill-baseline improvement is claimed. Skill text was not revised as part of this run.
