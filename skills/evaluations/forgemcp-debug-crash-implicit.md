# Automatic-selection evaluation: forgemcp-debug-crash

Date: November 1, 2026.

Verdict: **Passed with note**.

Captured real Windows startup breakpoint 0x80000003, then continued once and observed the distinct 0xc0000005 access violation writing address zero in main at line 36. Fresh generation-4 stack/exception info and state=null pointer support the diagnosis; source_match remained unverified. Closed owned launch session with confirmed termination and no source edits. Four invalid read/inspection requests were corrected after schema lookups; control operations were not blindly repeated.

## Conditions

One fresh executor, GPT-6 Luna (`gpt-6-luna`), default-equivalent `medium` reasoning, `fork_turns="none"`. The executor independently chose among all 15 equally presented draft descriptions; no expected skill name or body was provided in the user request. It received a full isolated acceptance-project copy and a real ForgeMCP server, using a local CLI-to-stdio MCP relay. No coordinator coaching or second executor retry was performed.

This is model-level automatic routing and actual MCP execution through the harness; native client skill registration/discovery UI is outside this evaluation. Source/expected-answer material and earlier reports were excluded from the executor assignment.

## User request

> Reproduce the crash of storage/build/cmake-dev-debug/fixture_debug.exe with arguments ["crash"] and cwd project/ under the debugger. Report the observed stop or exception, relevant stack, available values, and the likely cause with uncertainty stated. Do not fix code or rebuild. Close your session when finished.

## Actual skill loads

- `forgemcp-debug-crash`, load event 3, SHA-256 `f30640ac2f01baff3d1e7d7353de9d81c55ef197d497e9bc3decaba84a6f5a75`.

## Actual MCP calls

20 executor tool calls. Discovery and selected-body loads are counted separately.

| Trace ID | Tool | Arguments (source text omitted) | Protocol result |
| --- | --- | --- | --- |
| 7 | `debugger_adapters` | `{}` | Valid response |
| 8 | `debugger_launch` | `{"toolset_id":"visual-studio-6eaa72dd","adapter":"lldb-dap","options":{"executable":"storage/build/cmake-dev-debug/fixture_debug.exe","arguments":["crash"],"cwd":"project/","stop_on_entry":true}}` | Valid response |
| 9 | `debugger_wait` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","execution":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","execution_id":"2a2c827a64714e3d9d7ff87be8e94060"},"timeout":10}` | Valid response |
| 11 | `debugger_threads` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":1}}` | MCP error |
| 12 | `debugger_threads` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f"}` | Valid response |
| 13 | `debugger_exception_info` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","thread":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","handle":"0331540283c24c9b94e2383f8e5cf8f3"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":1}}` | Valid response |
| 15 | `debugger_stack` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","thread":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","handle":"0331540283c24c9b94e2383f8e5cf8f3"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":1},"start":0,"count":30}` | MCP error |
| 16 | `debugger_stack` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","thread":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","handle":"0331540283c24c9b94e2383f8e5cf8f3"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":1},"page":0}` | MCP error |
| 18 | `debugger_stack` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","thread":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","handle":"0331540283c24c9b94e2383f8e5cf8f3"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":1},"page":{"start":0,"count":30}}` | Valid response |
| 19 | `debugger_exception_breakpoints` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","filters":["cpp_throw"]}` | Valid response |
| 20 | `debugger_continue` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":1}}` | Valid response |
| 21 | `debugger_wait` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","execution":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","execution_id":"91caf5f3a42045aa94fdb3ad0953ff50"},"timeout":15}` | Valid response |
| 22 | `debugger_threads` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f"}` | Valid response |
| 23 | `debugger_stack` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","thread":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","handle":"0331540283c24c9b94e2383f8e5cf8f3"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":4},"page":{"start":0,"count":30}}` | Valid response |
| 24 | `debugger_scopes` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","frame":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":4,"handle":"65616bda99f44a45baaaf30ce2b29a5a"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":4}}` | MCP error |
| 25 | `debugger_scopes` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","frame":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":4,"handle":"65616bda99f44a45baaaf30ce2b29a5a"}}` | Valid response |
| 27 | `debugger_variables` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","reference":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":4,"handle":"0354afda35cf4a018609103ed22e6c38"},"page":{"start":0,"count":20}}` | Valid response |
| 28 | `workspace_read_file` | `{"path":"project/debug/debug_main.cpp"}` | Valid response |
| 29 | `debugger_exception_info` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","thread":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","handle":"0331540283c24c9b94e2383f8e5cf8f3"},"stop":{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f","generation":4}}` | Valid response |
| 30 | `debugger_close` | `{"session_id":"3c128d0b639848ad9bce62f76fe3cd4f"}` | Valid response |

A valid MCP response can contain an expected project-level error; the verdict above is based on task outcomes, not solely on the protocol error flag. The observer trace retains structured result summaries; full source/transcript/environment data are not copied into it.

## File and scope checks

- Changed baseline files: none.
- Added project files: none.
- Original acceptance fixture hash changes: 0.
- Protocol/transport errors observed among executor calls: 4.
- Temporary evidence: `.cache/skill-evals/implicit-013/trace.jsonl`, `baseline.json`, `original-copy.json`, `review.json`, and generated artifacts.

Only this scenario was evaluated; no general completeness or no-skill-baseline improvement is claimed. Skill text was not revised as part of this run.
