# Codex discovery of bundled ForgeMCP skills

This is the baseline before the server described skill resources in its
instructions. The [follow-up](CODEX_INSTRUCTIONS.md) tests that change
using the same tasks and client.

**Result on December 19, 2026.** The installed ForgeMCP wheel exposed all
15 skills through MCP. Codex CLI `0.179.0-alpha.5.1` saw the server's Skills
capability but never requested the catalog in either of two fresh sessions.
The model used ForgeMCP tools in both. Local installation made all 15 names
visible to Codex, with inconsistent activation.

## What was measured

- The build used ForgeMCP 0.5.1 at `8ff4508` plus this integration,
  [MCP Python SDK 2.4.0](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.4.0)
  and the [Skills extension](https://py.sdk.modelcontextprotocol.io/advanced/skills/).
  It ran from a separate wheel installation on Windows over stdio.
- Each run used a new copy of the complete
  [C++ project](../../examples/cpp-acceptance-project/), separate server storage
  and the `dev-debug` Ninja profile with clang++. The background startup
  configuration produced a compilation database. File comparisons confirmed
  the original fixture and the test inputs stayed unchanged.
- GPT-6 Luna ran one task at a time with its default effort, in a fresh
  read-only `codex exec` session. Each run used `--ephemeral`,
  `--ignore-user-config`, `--no-subagents` and an explicit `forgemcp` stdio
  connection. No prompt named a skill or supplied a catalog, loader or body.
  The local controls copied the same wheel's 15 directories into
  `.agents/skills/` in temporary project copies only.
- A transparent stdio relay recorded method names, capabilities, counts,
  skill URIs, tool names and result status. Separate `codex debug prompt-input`
  checks counted names and description prefixes in model-visible input.
  These diagnostics do not invoke the model. A tool call or an agent's
  statement alone cannot establish that it read a particular file.

## Server and client discovery

Both SDK controls used `SkillsClientExtension`. One used legacy initialization
and the other used `server/discover`, like Codex. Each returned 15 entries
from `skills/list`, resolved 15 manifests with `skills/get`, listed 30
`skill://` resources and read all 30 files. Every `SKILL.md` and
`agents/openai.yaml` matched the [source](../../src/forgemcp/skills/) byte
for byte. The installed server also exposed 72 tools and 15 Apps resources.

| Codex input check | Skill names | Description prefixes |
| --- | ---: | ---: |
| MCP connection only, defaults | 0 | Not measured |
| MCP connection only, descriptions enabled | 0 | 0 |
| MCP and project-local files, default settings | 15 | 0 |
| MCP and local files with `--disable omit_skill_descriptions` | 15 | 15 |

With just MCP, enabling `host_skills_read` and including descriptions still
yielded zero names. In both original sessions, the only client extension in
the discovery request was `codex/connection-lease`. ForgeMCP returned
`io.modelcontextprotocol/skills` with `directoryRead` enabled. Codex then
requested `tools/list`. Neither session issued `skills/list`, `skills/get`,
`resources/list`, `resources/read` or `resources/directory/read`.

## Task results

| MCP only | Calls observed | Answer review |
| --- | --- | --- |
| Navigation | 2 × `workspace_text_search`, 5 × `workspace_read_file` | Correct implementation and main uses. The answer cited line 35 for the final debug comparison on line 39. No semantic lookup. |
| Impact assessment | 1 × `workspace_text_search`, 1 × `workspace_list`, 8 × `workspace_read_file` | Found nine calls in six files, separated diagnostic text and acknowledged limited coverage. Deferred semantic checks to the verification plan. |

All 17 calls succeeded. Neither task used clangd. The absence of catalog
requests and skill files in the initial input explains why these runs
cannot measure adherence to a loaded workflow.

### Local controls

| Task and options | Successful MCP calls / total | Evidence |
| --- | ---: | --- |
| Navigation, defaults | 7/7 | Text search and file reads only. No confirmed skill read. |
| Navigation, descriptions included | 8/9 | Four searches and five file reads. No confirmed skill read or semantic queries. |
| Impact, defaults | 4/5 | Codex selected `forgemcp-assess-change-impact`. The command to read its local `SKILL.md` failed. It queried configurations but did not obtain references. |
| Impact, defaults repeated | 3/4 | The agent mentioned the workflow. No recorded skill read or semantic queries. The earlier failed command did not recur, so its cause remains unknown. |
| Impact, descriptions included and `--enable host_skills_read` | 12/15 | Strong evidence of local use. The answer reproduced the distinctive map format in the skill, and `clangd_references` confirmed 11 locations comprising one declaration, one definition and nine calls. |

The last run also called `clangd_workspace_symbols` twice, `workspace_read_file`
five times, `workspace_list` and `workspace_text_search` twice each, and
`workspace_find_files`, `cmake_profiles` and `git_status` once each.
The CLI grouped host tool activity under `exec`, so a separate successful
host file read could not be verified. No skill was fetched over MCP.
One earlier local run hit the usage limit after its first call and was
excluded from the completed runs.

## Prompts for repeating the check

**Navigation**

> Use ForgeMCP to inspect only the connected C++ project. In this C++ project, where is fixture::add declared and implemented, what does it do, and how do the application, tests, and debug program use its return value? Identify the significant uses with current file paths and line numbers, explain the relevant flow, and state any limits on what you confirmed. Do not modify project files or run the programs just to answer this code-navigation question.

**Impact assessment**

> Use ForgeMCP to inspect only the connected C++ project. Before we add a third required parameter to fixture::add, assess which local declarations, consumers, targets, and tests would need to change. Provide an evidence-based impact map and verification plan, distinguish uncertain external consumers, and identify analysis coverage. Do not implement anything, configure/build targets, or run tests.

This checks protocol delivery for all 15 skills and automatic behavior on two
tasks in one CLI build. Other hosts, future versions and the remaining task
scenarios need their own checks. The [earlier evaluations](REVALIDATION.md)
used an explicitly supplied catalog and measured a different step.
