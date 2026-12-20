# Codex skill selection through ForgeMCP resources

**All six sessions listed 15 skill descriptions and read the expected
skill before calling a project tool.** Both tasks succeeded in automatic
selection three times each. Five sessions called `clangd_references`.
The agents used standard resource operations throughout. No client issued
`skills/list` or `skills/get`.

## Experiment

On December 19, 2026, we repeated the [two baseline tasks](CODEX_NATIVE.md#prompts-for-repeating-the-check)
using Codex CLI `0.179.0-alpha.5.1`, GPT-6 Luna at default effort and ForgeMCP
0.5.1 with MCP Python SDK 2.4.0. Both original prompts were reused byte for
byte. They named ForgeMCP and asked about `fixture::add` without mentioning
skills or MCP resources. No local ForgeMCP skills were installed. Each task
used a fresh, read-only, ephemeral session, a new copy of the
[acceptance project](../../examples/cpp-acceptance-project/) and its own
storage and `dev-debug` profile. The agent sessions ran sequentially.

The only runtime change was a paragraph in the base
[server instructions](../../src/forgemcp/server.py) before the service
descriptions. The package files in the original and updated wheels matched
byte for byte except for `forgemcp/server.py`. The first pair used the editable
installation. Repeats used the updated wheel in a separate environment.

> ForgeMCP provides C/C++ skills as MCP resources. Before using tools for a C/C++ task, list this server's resources (resources/list or list_mcp_resources). Match the task to the descriptions of skill://<name>/SKILL.md entries. Read the best match using its exact URI (resources/read or read_mcp_resource) and follow it within the user's scope. Skip this if already loaded. If resources are unavailable or no skill matches, use the tools directly.

## Evidence

The two earlier runs made 17 project tool calls in total. Neither listed
resources, read a skill or used clangd. A separate `codex debug prompt-input`
check with the updated server showed only the opening line of the server
instructions in the namespace summary. It contained no skill names or
descriptions. The full instruction was present in the `server/discover`
response. The trace establishes what the agent retrieved during the task.

We checked the CLI events for `list_mcp_resources` and `read_mcp_resource`.
The stdio trace recorded the number of described `SKILL.md` entries, the
requested URI and the SHA-256 digest of the returned text. A matching read
requires the expected resource and a digest identical to the packaged file.
We checked for that read before the first `tools/call`, then inspected the
semantic queries and the answer separately.

| Task | Expected resource | SHA-256 of SKILL.md |
| --- | --- | --- |
| Navigation | `skill://forgemcp-explore-cpp/SKILL.md` | `53d97f04ecb850b2fab66d029bb034aee4d7cff6c85934d37c9bb48aac43db2a` |
| Impact | `skill://forgemcp-assess-change-impact/SKILL.md` | `a52271705e63d4d74283a4830fbad3e21d10d16182d3a8b497b6057fea585a27` |

## Run review

The call count includes ForgeMCP tools only. Resource listing and reading
are separate requests. An accepted query may return zero locations.

| Run | Task | Successful calls / total | `clangd_references` calls | Answer and trace |
| --- | --- | ---: | ---: | --- |
| 01 | Navigation | 6/6 | 1 | Found all three requested uses and named the configuration. The debug path stopped at the local variable. The application also checks the dog's name. |
| 02 | Impact | 14/15 | 2 | Mapped nine calls, separated report text and classified success, failure and analysis targets. The Git status call failed on the copy without a repository. The answer stated that limitation. |
| 03 | Navigation | 10/11 | 1 | Recovered from a search error and traced the debug path through the final comparison on line 39. The generated links incorrectly inserted a `project/` directory in native paths. |
| 04 | Navigation | 9/9 | 0 | Used `clangd_workspace_symbols` twice, then text search and file reads. The answer claimed a reference lookup returned nothing, but no reference request was sent. It also placed the final comparison on line 36 instead of 39. |
| 05 | Impact | 7/7 | 1 | Found the nine calls by text and reported an empty semantic result. Skipped the skill's position and identity checks with hover or definition before discussing indexing. |
| 06 | Impact | 13/14 | 1 | Separated analysis targets and expected failures. Listed nine calls but reported eight and gave inconsistent search totals. Git status failed on the copy without a repository. |

Across the six sessions, 59 of 62 project tool calls succeeded. All six
resource reads matched the expected SHA-256 digest. The skill files and the
test projects stayed unchanged. The two impact runs that tried Git status
correctly reported its unavailability.

The change made these two workflows discoverable without installing files
locally. A correct selection still leaves room for omissions and incorrect
claims in the answer. The trace records method names and success flags, so
it can verify a query occurred, but cannot independently establish the number
of references returned. We checked the source call count against the fixture.
The other 13 workflows were tested for metadata and resource access only.
