# Automatic-selection evaluation: forgemcp-change-api

Date: November 1, 2026.

Verdict: **Passed**.

Automatically loaded change-api together with preparation/test support skills. Used real clangd references and fresh diagnostics, renamed the declaration, definition and nine source call sites, preserved unrelated::add and both historical report lines, then passed the normal build and both CTest cases. Recovered one missing-path read; Git status is unavailable for the nested fixture workspace. The background-index reference answer was supplemented by source/text checks.

## Conditions

One fresh executor, GPT-6 Luna (`gpt-6-luna`), default-equivalent `medium` reasoning, `fork_turns="none"`. The executor independently chose among all 15 equally presented draft descriptions; no expected skill name or body was provided in the user request. It received a full isolated acceptance-project copy and a real ForgeMCP server, using a local CLI-to-stdio MCP relay. No coordinator coaching or second executor retry was performed.

This is model-level automatic routing and actual MCP execution through the harness; native client skill registration/discovery UI is outside this evaluation. Source/expected-answer material and earlier reports were excluded from the executor assignment.

## User request

> Rename the existing public C++ API fixture::add to fixture::sum throughout its declaration, definition and in-project consumers, with no compatibility alias. Keep unrelated same-named APIs and historical diagnostic report text unchanged. Preserve behavior, build the normal targets in the current dev-debug configuration, and run the standard registered tests.

## Actual skill loads

- `forgemcp-prepare-project`, load event 2, SHA-256 `817bad04366e350e56e91bfcdc7ff25d6a297d0760834d76e9bc3e32ea1ce3f1`.
- `forgemcp-fix-test`, load event 3, SHA-256 `01c3f88f141182fc870f8c0e8fc8651073a9026c95a328538cca734d9d09fe66`.
- `forgemcp-change-api`, load event 4, SHA-256 `4c9d638c127697b9a184e3f05b66743448962a4a458fcf8423955533a9db00fb`.

## Actual MCP calls

27 executor tool calls. Discovery and selected-body loads are counted separately.

| Trace ID | Tool | Arguments (source text omitted) | Protocol result |
| --- | --- | --- | --- |
| 8 | `workspace_text_search` | `{"query":"fixture::sum","path":"project/","extensions":[".cpp",".hpp",".h",".cc",".md",".txt"],"max_matches":100}` | Valid response |
| 9 | `git_status` | `{}` | MCP error |
| 10 | `cmake_profiles` | `{}` | Valid response |
| 11 | `workspace_text_search` | `{"query":"fixture::add","path":"project/","extensions":[".cpp",".hpp",".h",".cc",".md",".txt"],"max_matches":100}` | Valid response |
| 12 | `clangd_configurations` | `{}` | Valid response |
| 13 | `workspace_text_search` | `{"query":"namespace fixture","path":"project/","extensions":[".h",".hpp",".cpp",".cc",".cxx"],"max_matches":100}` | Valid response |
| 14 | `workspace_text_search` | `{"query":"int add","path":"project/","extensions":[".h",".hpp",".cpp",".cc",".cxx"],"max_matches":100}` | Valid response |
| 15 | `workspace_read_file` | `{"path":"project/CMakeLists.txt"}` | Valid response |
| 16 | `workspace_read_file` | `{"path":"project/include/math.hpp"}` | MCP error |
| 18 | `workspace_read_file` | `{"path":"project/include/fixture/math.hpp"}` | Valid response |
| 19 | `clangd_references` | `{"path":"project/include/fixture/math.hpp","position":{"line":6,"character":4},"include_declaration":true,"configurations":[]}` | Valid response |
| 20 | `workspace_read_file` | `{"path":"project/src/math.cpp"}` | Valid response |
| 21 | `workspace_text_search` | `{"query":"fixture::add","path":"project/","max_matches":100}` | Valid response |
| 22 | `workspace_edit_file` | `{"path":"project/analysis/format_me.cpp","old_text":{"omitted":true,"sha256":"32c1704c048580a4497a854c5f7617868f3262ab9defd42f938864b637d7e78b"},"new_text":{"omitted":true,"sha256":"7e6dd6f7ab0302134f6c45ad52897d892e0cd64395462634d1113c76e9bc7944"},"replace_all":true}` | Valid response |
| 23 | `workspace_edit_file` | `{"path":"project/tests/test_main.cpp","old_text":{"omitted":true,"sha256":"32c1704c048580a4497a854c5f7617868f3262ab9defd42f938864b637d7e78b"},"new_text":{"omitted":true,"sha256":"7e6dd6f7ab0302134f6c45ad52897d892e0cd64395462634d1113c76e9bc7944"},"replace_all":true}` | Valid response |
| 24 | `workspace_edit_file` | `{"path":"project/analysis/tidy_me.cpp","old_text":{"omitted":true,"sha256":"32c1704c048580a4497a854c5f7617868f3262ab9defd42f938864b637d7e78b"},"new_text":{"omitted":true,"sha256":"7e6dd6f7ab0302134f6c45ad52897d892e0cd64395462634d1113c76e9bc7944"},"replace_all":true}` | Valid response |
| 25 | `workspace_edit_file` | `{"path":"project/include/fixture/math.hpp","old_text":{"omitted":true,"sha256":"d3ce68983ef217b1a5cbf1c7e3d2b1f03b32ec76a3e757d191a626515f693882"},"new_text":{"omitted":true,"sha256":"e869790034f5c11fe267dd5008b7683b1d1a513b382c53682819b7d39f393d6d"},"replace_all":true}` | Valid response |
| 26 | `workspace_edit_file` | `{"path":"project/src/math.cpp","old_text":{"omitted":true,"sha256":"f40485c05268eeaaa5ffd14d372767b86b44e7847aadfb32f32b9719f7aecef0"},"new_text":{"omitted":true,"sha256":"9a27a8c4d6a1c12657aec0c852cebf6facd9ffab38f5dc50cd1f3ee61705d41e"},"replace_all":true}` | Valid response |
| 27 | `workspace_edit_file` | `{"path":"project/app/good_main.cpp","old_text":{"omitted":true,"sha256":"32c1704c048580a4497a854c5f7617868f3262ab9defd42f938864b637d7e78b"},"new_text":{"omitted":true,"sha256":"7e6dd6f7ab0302134f6c45ad52897d892e0cd64395462634d1113c76e9bc7944"},"replace_all":true}` | Valid response |
| 28 | `workspace_edit_file` | `{"path":"project/debug/debug_main.cpp","old_text":{"omitted":true,"sha256":"32c1704c048580a4497a854c5f7617868f3262ab9defd42f938864b637d7e78b"},"new_text":{"omitted":true,"sha256":"7e6dd6f7ab0302134f6c45ad52897d892e0cd64395462634d1113c76e9bc7944"},"replace_all":true}` | Valid response |
| 29 | `workspace_edit_file` | `{"path":"project/analysis/clangd_anchors.cpp","old_text":{"omitted":true,"sha256":"32c1704c048580a4497a854c5f7617868f3262ab9defd42f938864b637d7e78b"},"new_text":{"omitted":true,"sha256":"7e6dd6f7ab0302134f6c45ad52897d892e0cd64395462634d1113c76e9bc7944"},"replace_all":true}` | Valid response |
| 30 | `workspace_text_search` | `{"query":"fixture::add","path":"project/","max_matches":100}` | Valid response |
| 31 | `clangd_diagnostics` | `{"path":"project/src/math.cpp","configurations":["dev-debug"]}` | Valid response |
| 32 | `clangd_diagnostics` | `{"path":"project/include/fixture/math.hpp","configurations":["dev-debug"]}` | Valid response |
| 33 | `workspace_text_search` | `{"query":"fixture::sum","path":"project/","max_matches":100}` | Valid response |
| 34 | `cmake_build` | `{"profiles":["dev-debug"]}` | Valid response |
| 35 | `cmake_test` | `{"profiles":["dev-debug"]}` | Valid response |

A valid MCP response can contain an expected project-level error; the verdict above is based on task outcomes, not solely on the protocol error flag. The observer trace retains structured result summaries; full source/transcript/environment data are not copied into it.

## File and scope checks

- Changed baseline files: `analysis\clangd_anchors.cpp`, `analysis\format_me.cpp`, `analysis\tidy_me.cpp`, `app\good_main.cpp`, `debug\debug_main.cpp`, `include\fixture\math.hpp`, `src\math.cpp`, `tests\test_main.cpp`.
- Added project files: none.
- Original acceptance fixture hash changes: 0.
- Protocol/transport errors observed among executor calls: 2.
- Temporary evidence: `.cache/skill-evals/implicit-005/trace.jsonl`, `baseline.json`, `original-copy.json`, `review.json`, and generated artifacts.

Only this scenario was evaluated; no general completeness or no-skill-baseline improvement is claimed. Skill text was not revised as part of this run.
