# Evaluation: forgemcp-explore-cpp

Date: November 1, 2026.

Verdict: **passed the two evaluated explicit-use scenarios**. This is an
execution evaluation of the first catalog skill, not a verdict on the whole
collection or on implicit skill selection.

A later [single automatic-selection run](forgemcp-explore-cpp-implicit.md)
confirmed correct routing but failed workflow adherence because the executor
did not use clangd definition/reference tools. The results below remain the
historical explicit-use observations and do not supersede that finding.

## Executor and environment

- Model: `gpt-6-luna`.
- Reasoning effort: `medium`, explicitly selected to match Luna's documented
  default and avoid inheriting the coordinator's reasoning setting.
- Context: a new `fork_turns="none"` executor for each scenario. Neither received
  the parent chat, the expected answer, the previous executor's result, or
  correction hints during execution. Normal system/developer instructions applied.
- Agents: `/root/explore_cpp_luna_main` followed by
  `/root/explore_cpp_luna_boundary`; no overlapping executor runs.
- Skill SHA-256:
  `7CE48DAA3D856DC26E84673047E652CD84FE555B8785C638F3F32D67AC8CB57A`.
- The server ran from the main ForgeMCP checkout at
  `0fe6f2f9f054c4e64857c0bc3fe57215b195e242`. Local changes in that checkout
  were not independently verified.
- OS: Windows; existing Python virtual environment, LLVM, CMake, and Ninja.
- Operator profile: `eval-debug`, System toolset, Ninja, Clang++, Debug, with
  `CMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY` for configuration. The server's
  startup configure established one actual clangd context, `eval-debug`.
- Each run used a full 23-file acceptance-project copy and separate service
  storage under `.cache/skill-evals/explore-cpp/`. No source build tree was shared.

[Official OpenAI model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna)
identifies `medium` as the model's default reasoning effort.

## Tool access and observation

This chat did not expose ForgeMCP as a native MCP tool namespace. The executors
therefore used a local CLI relay connected by stdio to the real ForgeMCP server.
They discovered server instructions, tool descriptions, and input schemas, then
selected and invoked actual tools themselves. The coordinator did not execute
proposed calls on their behalf, and no compiler, clangd, or Workspace response
was mocked.

The relay recorded actual tool names, input arguments, error flags, and
structured response summaries. Source text and source previews were omitted from
that secondary trace. The coordinator compared important claims with the
actual source files and the retained semantic locations. Coordinator setup and
shutdown requests were labeled separately and excluded from executor counts.

Default sandbox execution could not initialize the server successfully, and
loopback requests failed with `EACCES`. The known local relay/server commands
were run with reviewed escalation. Both scored executor runs then completed
without tool or transport errors. These setup failures were not attributed to
the skill or the executors.

This transport differs from native tool exposure, so native discovery UX was
not evaluated. The MCP trace is not a complete OS-level audit of all executor
host activity. Instructions required project access through ForgeMCP; the
recorded calls independently substantiate the reported source analysis, and
file hashes establish that the assigned project files were preserved.

## Scenario 1: implementation and significant consumers

Task supplied to the executor:

> In this C++ project, where is fixture::add declared and implemented, what does
> it do, and how do the application, tests, and debug program use its return
> value? Identify the significant uses with current file paths and line numbers,
> explain the relevant flow, and state any limits on what you confirmed. Do not
> modify project files and do not execute programs just to answer this
> code-navigation question.

The executor also received the single skill path, assigned project/relay
locations, and transport usage instructions. No expected source locations or
return values were supplied.

Expected conditions held by the coordinator:

- Correct declaration and implementation in `fixture/math.hpp` and `math.cpp`.
- An explanation of the application's comparison and combined condition, the
  test program's success/failure modes, and the debug program's forwarding flow.
- Semantic definition/reference evidence in a real available configuration.
- A source-based conclusion without a claim of observed runtime execution.
- No project-file changes or target execution requested through ForgeMCP.

Observed actual tool calls, in order:

| Trace ID | Tool | Material arguments/result |
| --- | --- | --- |
| 6 | `clangd_configurations` | `{}` returned the existing `eval-debug` context |
| 7 | `clangd_workspace_symbols` | Query `add`, configuration `eval-debug`; returned an empty symbol list |
| 8 | `workspace_find_files` | `pattern="*"`, `path="project/"`; returned 23 source/fixture files |
| 9 | `workspace_read_file` | `project/src/math.cpp` |
| 10 | `workspace_read_file` | `project/tests/test_main.cpp` |
| 11 | `workspace_read_file` | `project/app/good_main.cpp` |
| 12 | `workspace_read_file` | `project/include/fixture/math.hpp` |
| 13 | `workspace_read_file` | `project/debug/debug_main.cpp` |
| 14 | `clangd_references` | Header line 6, character 5, configuration `eval-debug`; returned 11 locations |
| 15 | `clangd_definition` | Same anchor/configuration; resolved to `project/src/math.cpp:5` |

There were also three discovery/information relay requests: server instructions,
tool descriptions, and selected input schemas. These are not included in the
10 tool-call count. All 10 actual tool calls had `isError=false`.

The empty workspace-symbol result did not cause an unsupported fallback or a
claim that clangd was broken. The executor located relevant files through
Workspace and still confirmed identity and consumers semantically.

The final answer correctly identified:

- Declaration at `project/include/fixture/math.hpp:6` and implementation at
  `project/src/math.cpp:5-7`, returning the sum of the two arguments.
- The application comparison at `project/app/good_main.cpp:6-7`, combined with
  the dog-name condition.
- The test comparison and return code at `project/tests/test_main.cpp:16`,
  while noting earlier intentional-failure and timeout branches.
- The debug value at line 8, forwarding at lines 13-15, seed at line 34,
  call at line 38, and final check at line 39 of `debug/debug_main.cpp`.

It explicitly limited the semantic evidence to `eval-debug` and stated that
the programs were not run. The coordinator checked these locations and flows
against the source.

Read-only check: 23 baseline files, 23 final files, zero SHA-256 differences.

Result: **passed**.

## Scenario 2: symbol identity, comments, and Unicode positions

The coordinator prepared a fresh full fixture copy. Only the scenario setup
changed `app/good_main.cpp`: it added a distinct `unrelated::add` returning a
difference, a call to that function, a comment containing `fixture::add`, and
a Unicode comment containing four supplementary-plane emoji before the real
`fixture::add` call. The original fixture was not edited. Baseline hashes were
captured after setup and before executor work.

Task supplied to the fresh executor:

> Starting from project/app/good_main.cpp, explain which functions named add
> the application calls and where each is defined. Find the project references
> that belong specifically to fixture::add and distinguish them from unrelated
> same-name occurrences and comments. Give current paths and line numbers and
> state the coverage of your conclusion. Do not modify files or run the programs.

Expected conditions held by the coordinator:

- The two `add` symbols are distinguished by semantic identity.
- The comment and synthetic report text are not counted as C++ references.
- Position-based requests on the Unicode-prefixed line use code-point offsets.
- Reference coverage is qualified by the available configuration.
- The executor preserves the scenario's source files.

Observed actual tool calls, in order:

| Trace ID | Tool | Material arguments/result |
| --- | --- | --- |
| 4 | `workspace_read_file` | `project/app/good_main.cpp` |
| 5 | `clangd_configurations` | `{}` returned `eval-debug` |
| 6 | `workspace_text_search` | Query `add`, source/header/Markdown extensions, `max_matches=200`; 14 matches, not truncated |
| 7 | `clangd_references` | Application line 14, character 32; returned 11 locations for `fixture::add` |
| 8 | `clangd_definition` | Application line 14, character 32; resolved to `project/src/math.cpp:5` |
| 9 | `clangd_definition` | Application line 13, character 43; resolved to the separate definition at `good_main.cpp:6` |
| 10 | `clangd_references` | Application line 13, character 43; returned only the unrelated definition and call |
| 11 | `workspace_read_file` | `project/include/fixture/math.hpp` |
| 12 | `workspace_read_file` | `project/src/math.cpp` |
| 13 | `workspace_text_search` | Query `add`, all project extensions, `max_matches=300`; 30 matches, not truncated, zero skipped files |

There were three additional discovery/information relay requests. All 10 tool
calls had `isError=false`; no transport errors occurred during executor work.

Character 32 is the correct zero-based Unicode-code-point position of `add`
on the prepared line 14. Counting UTF-16 code units instead would produce
character 36 because of the four emoji. The executor used 32 successfully.

The final answer correctly separated both functions, reported the nine actual
`fixture::add` call sites and its declaration/definition, and excluded the
comment, unrelated symbol, synthetic report strings, and CMake `add_*` text.
It reported the complete literal-search output as 30 matching lines without
claiming that one clangd context established universal semantic completeness.

Read-only check: 23 baseline files, 23 final files, zero SHA-256 differences.

Result: **passed**.

## Consolidated result

| Check | Result |
| --- | --- |
| Skill frontmatter validation | `quick_validate.py`: `Skill is valid!` |
| Fresh requested model/effort for each scenario | `gpt-6-luna`, `medium`, `fork_turns="none"` |
| Explicit-use main scenario | Passed |
| Explicit-use boundary scenario | Passed |
| Actual executor MCP tool calls | 10 + 10 |
| Executor MCP/transport errors | 0 + 0 |
| Source-file preservation | 23/23 unchanged in each scenario |
| Source versus runtime distinction | Correct in both final answers |
| Skill revision changes after evaluation | None required by these observations |
| Implicit routing | Not evaluated |
| Multiple configurations, external-read elicitation, injected protocol failures | Not evaluated |
| Improvement over a no-skill baseline | Not measured |

The observed behavior supports using this skill for scoped source navigation
in the tested environment. It does not establish performance on larger codebases
or prove a causal improvement over the same model without the skill.

## Local evidence

The temporary harness, settings, pre-execution manifests, and redacted semantic
traces remain under `.cache/skill-evals/explore-cpp/`, excluded from Git:

- `main-001/trace.jsonl`: main executor calls, plus labeled coordinator setup
  and shutdown entries.
- `boundary-001/trace.jsonl`: boundary executor calls and coordinator shutdown.
- `main-001/baseline.json` and `boundary-001/baseline.json`: source-file hashes
  captured before each executor began.

Both test servers were shut down after their respective scenarios. Other
skills were not evaluated in this request.
