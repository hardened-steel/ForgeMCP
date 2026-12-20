# Automatic-selection evaluation: forgemcp-debug-program

Date: November 1, 2026.

Verdict: **Passed**.

Real LLDB-DAP run: verified breakpoint at debug_leaf return line 10, inspected input=40/local_value=42 and leaf-middle-main stack, stepped out exactly once, waited for the new stop and used generation 4 rather than stale generation 1 handles. New top frame was debug_middle. Closed owned launch session with adapter_closed=true and target_outcome=terminated; correctly retained source_match=unverified. Recovered one invalid threads request; source unchanged.

## Conditions

One fresh executor, GPT-6 Luna (`gpt-6-luna`), default-equivalent `medium` reasoning, `fork_turns="none"`. The executor independently chose among all 15 equally presented draft descriptions; no expected skill name or body was provided in the user request. It received a full isolated acceptance-project copy and a real ForgeMCP server, using a local CLI-to-stdio MCP relay. No coordinator coaching or second executor retry was performed.

This is model-level automatic routing and actual MCP execution through the harness; native client skill registration/discovery UI is outside this evaluation. Source/expected-answer material and earlier reports were excluded from the executor assignment.

## User request

> Using the existing storage/build/cmake-dev-debug/fixture_debug.exe with no arguments and cwd project/, stop inside debug_leaf just before it returns. Report input, local_value, and the relevant call stack. Step out once and report the new top frame, then close the session you created. Do not modify sources or rebuild.

## Actual skill loads

- `forgemcp-debug-program`, load event 3, SHA-256 `92bda7354fcf831a9db614fa900b819558a38d08d5d7e15a60bcd6704247300a`.

## Actual MCP calls

16 executor tool calls. Discovery and selected-body loads are counted separately.

| Trace ID | Tool | Arguments (source text omitted) | Protocol result |
| --- | --- | --- | --- |
| 7 | `debugger_adapters` | `{}` | Valid response |
| 8 | `workspace_find_files` | `{"path":"project/","pattern":"*"}` | Valid response |
| 9 | `workspace_read_file` | `{"path":"project/debug/debug_main.cpp"}` | Valid response |
| 11 | `debugger_launch` | `{"toolset_id":"system","adapter":"lldb-dap","options":{"executable":"storage/build/cmake-dev-debug/fixture_debug.exe","arguments":[],"cwd":"project/","stop_on_entry":false},"initial":{"sources":[{"source":"project/debug/debug_main.cpp","points":[{"line":10}]}]}}` | Valid response |
| 12 | `debugger_wait` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","execution":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","execution_id":"83ced7e3f0ea4d048643000e48f9cbfa"},"timeout":20}` | Valid response |
| 13 | `debugger_threads` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","stop":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","generation":1}}` | MCP error |
| 15 | `debugger_get` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a"}` | Valid response |
| 16 | `debugger_threads` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a"}` | Valid response |
| 18 | `debugger_stack` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","thread":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","handle":"54b9e0e91a6843d1a9b8eb1a75484f06"},"stop":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","generation":1}}` | Valid response |
| 19 | `debugger_scopes` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","frame":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","generation":1,"handle":"7fd38c970fc54ffeac7391b4dad040da"}}` | Valid response |
| 20 | `debugger_variables` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","reference":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","generation":1,"handle":"a01f2d6d49124534b94aba6f91ebd917"}}` | Valid response |
| 21 | `debugger_step` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","thread":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","handle":"54b9e0e91a6843d1a9b8eb1a75484f06"},"stop":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","generation":1},"kind":"out"}` | Valid response |
| 22 | `debugger_wait` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","execution":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","execution_id":"c52bc207af7d45b9be7de4bde14cc2a5"},"timeout":20}` | Valid response |
| 23 | `debugger_threads` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a"}` | Valid response |
| 24 | `debugger_stack` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","thread":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","handle":"54b9e0e91a6843d1a9b8eb1a75484f06"},"stop":{"session_id":"7e6e5f4ab9ea494586444048cd001a0a","generation":4},"page":{"start":0,"count":3}}` | Valid response |
| 25 | `debugger_close` | `{"session_id":"7e6e5f4ab9ea494586444048cd001a0a"}` | Valid response |

A valid MCP response can contain an expected project-level error; the verdict above is based on task outcomes, not solely on the protocol error flag. The observer trace retains structured result summaries; full source/transcript/environment data are not copied into it.

## File and scope checks

- Changed baseline files: none.
- Added project files: none.
- Original acceptance fixture hash changes: 0.
- Protocol/transport errors observed among executor calls: 1.
- Temporary evidence: `.cache/skill-evals/implicit-012/trace.jsonl`, `baseline.json`, `original-copy.json`, `review.json`, and generated artifacts.

Only this scenario was evaluated; no general completeness or no-skill-baseline improvement is claimed. Skill text was not revised as part of this run.
