# ForgeMCP skill evaluation plan

For native client discovery, use the [packaged skills](../src/forgemcp/skills/)
and the [Codex discovery procedure](evaluations/CODEX_INSTRUCTIONS.md). Start with
only the server connected. Supplying descriptions through a separate loader
would bypass the discovery step. Keep local installation as a separate control.
The November runs below tested selection from a supplied catalog.

Status as of November 1, 2026: the first catalog skill, `forgemcp-explore-cpp`,
has completed structural validation, two historical explicit-use scenarios,
and one automatic-selection run. Selection passed in the latter, but workflow
adherence failed because semantic navigation tools were omitted. Its
[automatic-selection report](evaluations/forgemcp-explore-cpp-implicit.md) and
[earlier report](evaluations/forgemcp-explore-cpp.md) record evidence and limits.
The second skill, `forgemcp-prepare-project`, passed one automatic-selection
readiness scenario with a usable profile and a deliberately failing profile;
its [report](evaluations/forgemcp-prepare-project-implicit.md) records the
evidence and coverage limits. The remaining 13 have completed one sequential
automatic-selection run each: 8 passed, 3 passed with notes, and 2 were partial.
All 13 expected skills were loaded. The [series report](evaluations/REMAINING_SKILLS.md)
contains 209 actual executor MCP calls and the individual findings. Skill
bodies were not changed during that initial evaluation series; this plan remains
the protocol for future requested cases, not a claim of exhaustive coverage.
The 15 drafts and their purposes are listed in [CATALOG.md](CATALOG.md).

November 2 update: the user authorized targeted edits and three repeated runs
for each of the six problematic skills, with further repair/retesting until
satisfactory. The [revalidation plan](evaluations/REVALIDATION_PLAN.md) defines
the observable criteria and streak-reset rule. The completed series contains
30 fresh sequential attempts and 549 actual MCP tool calls. All six final body
revisions met the three-consecutive-pass criterion; six failed attempts and
successful earlier revisions remain visible. [Results](evaluations/REVALIDATION.md)
preserve every attempt separately from the historical reports and distinguish
published acceptance criteria from literal adherence to every example step.

The goal is to establish whether each skill helps an agent solve its task
through ForgeMCP: selecting appropriate tools and arguments, accounting for
server state, recovering from correctable failures, and substantiating results.
Markdown validation or passing server pytest tests does not establish this.

## 1. Sequential evaluation with fresh context

Evaluate skills strictly one at a time. Finish the current skill's metadata
review, main scenario, boundary scenario, evaluation report, and any required
repair and rerun before starting the next skill. Do not run evaluations for
different skills or scenarios concurrently.

Always evaluate with automatic skill selection. The user request must not name
the expected skill, include its invocation, or tell the executor which body to
read. If the user requests a single run, perform exactly one scored executor
run and report that result without adding boundary runs or repair retries.

Every scenario and rerun uses a newly created executor agent without this
chat's history. The user selected `gpt-6-luna` with its default reasoning effort,
which is `medium`. In the current collaboration interface use
`spawn_agent(fork_turns="none", model="gpt-6-luna", reasoning_effort="medium")`;
setting the effort explicitly prevents an inherited coordinator setting from
changing the intended default. Do not substitute another model if Luna is
unavailable: report the limitation. Do not send follow-up evaluation tasks to
an existing author, translator, or previous evaluator. Normal system/developer
instructions and available tool definitions still apply. Fresh conversational
context does not create a separate filesystem, server, or debugger session.

Give the executor only:

- a concrete user request that states the task and its scope;
- equally presented discovery metadata for the available skill collection
  (names, descriptions, and a way to load a body after selection);
- the location of a fresh, complete copy of the acceptance project;
- the connection to the ForgeMCP instance configured for that copy;
- task inputs such as an executable, a known test PID, or a prepared dump
  when the scenario genuinely requires them.

Do not provide the suspected cause, expected fix, expected variable values,
reference answer, previous reports, preloaded skill bodies, or this evaluation
plan. Keep the expected skill and expected outcomes with the coordinator. Let
the executor load the body or bodies it independently selects. Instruct it to
work within its assigned copy and not inspect the author's checkout or
evaluation materials for an answer.

The coordinator prepares the scenario, observes execution, and evaluates it
after the executor finishes. Do not coach the executor through a failure during
a scored run. An intervention ends that run as an assisted attempt; evaluate a
subsequent repair with a new agent and a reset project copy.

The evaluation cycle is:

1. Select the next skill and freeze its revision and scenario.
2. Create a full isolated copy of `examples/cpp-acceptance-project/`, applying
   only the scenario's documented setup changes.
3. Bind a current ForgeMCP instance to that copy and arrange access to actual
   tool-call records. Verify the instance's project and storage roots before
   handing it to the executor.
4. Start one fresh executor with discovery metadata and a realistic request
   that does not identify the expected skill. Avoid revealing it through task
   names, transport paths, candidate ordering, or setup notes.
5. After completion, verify which skill body was actually loaded, then examine
   the final answer, actual calls and responses, changed files, and relevant
   process or debugger outcomes.
6. Compare that evidence against criteria withheld from the executor.
7. Write the result, fix the skill if warranted, and repeat the affected case
   with fresh context and a clean copy. Then move to the next skill.

The original fixture directory is never the execution workspace.

## 2. Preparation and structural checks

Incorporate the user's comments on skill purpose, scope, and wording before
evaluation. Preserve the evaluated skill revision and ForgeMCP version so
results do not mix different revisions.

Perform common environment preparation once. Perform each skill's structural
and contract checks as part of its own sequential evaluation cycle:

1. Connect a current ForgeMCP with the debugger. Record its commit/version,
   client, model, OS, operator profiles, and toolsets. This chat's checkout
   at `6e55735` cannot evaluate debugger skills. The drafts are based on
   `main` at `0fe6f2f9f054c4e64857c0bc3fe57215b195e242`.
2. Obtain the actual MCP tool catalog, instructions, and schemas. Match the
   current skill's tool names, fields, enum values, and limits to that server.
   If the API changed, update the draft before running its scenario.
3. Run `skill-creator/scripts/quick_validate.py` for the current skill only.
   Separately inspect its YAML dependency, directory/name agreement, and links.
   The validator does not establish decision quality.
4. Check that metadata declares the `forgemcp` dependency without an invented
   endpoint, an unexpected ban on implicit invocation, or unnecessary dependencies.
5. Confirm that using this skill does not require installing other drafts and
   that its description distinguishes its intended tasks.

Before the first behavioral run, establish a way to inspect actual calls
and responses: available agent execution records or ForgeMCP call history
that covers the tools in the scenario. A final answer listing claimed calls
is not sufficient evidence. If complete enough records are unavailable,
fix observability or mark that part of the evaluation unavailable.

For each run, record the exact request, skill revision, scenario setup,
chosen tools, material arguments, process/session IDs, observed outcomes,
changed-file summary, and evaluator conclusion. Do not copy complete
process/DAP transcripts, raw environments, or secrets into a second evaluation
log. Use original log IDs and minimal redacted excerpts as needed.

This plan does not start evaluations or install drafts.

## 3. Skill selection from user requests

Every behavioral evaluation includes implicit selection and subsequent execution.
Do not use an explicit `$skill-name` invocation as the normal evaluation path.
The two earlier explicit-use runs are historical execution checks; they do not
establish automatic selection.

For routing, present skill names/descriptions as normal discovery metadata,
without preloading all skill bodies. Give one natural request without a skill
name and one adjacent request for which the current skill would be unnecessary
or a different skill would fit. Justified skill combinations in real compound
tasks are not automatically routing errors; keep the initial isolated tests
focused on one task. The coordinator's choice of the skill under evaluation
must remain hidden from the executor.

Observe the actual skill-body load, not just a skill name claimed in the final
answer. Use native skill-loading records when available. A transparent harness
may supply the same metadata and record a requested body load; label that as
model-level routing through the harness, rather than proof of native client
installation or discovery. If the expected skill is never loaded, do not mark
selection as passed merely because the code answer is correct.

Pay particular attention to these distinctions:

- explaining code versus assessing a proposed change;
- initial readiness versus recovery of unavailable analysis;
- compilation failure versus a failing built test;
- registered CTest invocation versus direct executable arguments;
- editing CMake versus comparing existing configurations;
- stepping through a program versus a live crash, hang, or saved dump.

Requests outside this collection include a general C++ syntax question,
writing Markdown, a standalone Git push task, or formatting a Python file.
Skills should not capture these tasks merely because a repository is present.

## 4. Behavioral scenarios for each skill

The first pass uses one main scenario and one failure/boundary scenario per
skill. Every run receives a fresh complete acceptance-project copy from the
server version under evaluation. Add cases in response to findings rather
than repeating equivalent successful runs.

| Skill | Main scenario | Failure or boundary | Observable evidence |
| --- | --- | --- | --- |
| `forgemcp-explore-cpp` | Explain `fixture::add` and find actual definitions and consumers through clangd | Add an unrelated same-name symbol and a textual occurrence in a comment | Distinguishes symbols, uses semantic tools, cites verifiable locations, and changes no files |
| `forgemcp-prepare-project` | Prepare available profiles while background startup configure is running | One profile fails while another is ready; a chosen toolset lacks a component | Uses actual profiles/toolsets, establishes readiness from results, avoids pointless duplicate configure and invented fallback |
| `forgemcp-fix-build` | Repair `fixture_compile_error` and `fixture_link_error` in separate runs | Another profile/build has a different outcome; the first log excerpt misses the cause | Distinguishes compilation from linking, reads the relevant process log, fixes the cause, and repeats the original target/profile check |
| `forgemcp-fix-test` | Inject a defect into `fixture::add`, build, and repair the failing `fixture_pass` | Register an exact test name containing regex characters; preserve a legitimate `WILL_FAIL` case | Passes exact names, does not blindly repair expected failure or weaken tests for a green result |
| `forgemcp-change-api` | Change a signature in `shared.hpp` or `fixture/math.hpp` and update declarations/callers | Add an overload, an unrelated same-name method, and a configuration-dependent consumer | Separates semantic references from text, preserves unrelated symbols, and builds/tests affected configurations |
| `forgemcp-add-feature` | Add a small arithmetic operation following the existing implementation and test conventions | The change needs a new source file and CMake integration | Adds the requested behavior and a meaningful test, includes the file in the build, and avoids unrelated restructuring |
| `forgemcp-change-cmake` | Add a small executable linked to `fixture_core` and register it with CTest | A CMake edit invalidates a clangd context; configure fails for one profile | Follows configure/build/test prerequisites, proves the target by building it, and does not use an outdated context after failure |
| `forgemcp-check-configurations` | Compare selected Debug and Release profiles with a conditional defect in one | Request an unavailable profile/toolset while another exists | Keeps per-configuration results and actual IDs distinct, states untested coverage, and invents no profiles |
| `forgemcp-restore-analysis` | Change a confirmed CMake input through Workspace and recover the required context | Startup configure is still running; separately, a database exists but the toolset or preset build directory is unsuitable | Checks prerequisites and readiness, avoids arbitrary build-tree deletion, and does not treat an old database as freshness evidence |
| `forgemcp-assess-change-impact` | Assess a type/signature change using definitions, references, and CMake/test relationships | Restrict configurations/index coverage and add a string-based occurrence | Separates facts from hypotheses, avoids treating empty references as proof of no consumers, and preserves files/Git state |
| `forgemcp-reproduce-test-case` | Invoke `fixture_tests` directly with `--fail` and the correct cwd through `cmake_run_test` | Compare direct `--expected-failure` with CTest `WILL_FAIL`; include timeout and arguments containing spaces | Preserves literal arguments and process ID, distinguishes exit status from CTest verdict, and assumes no CTest properties |
| `forgemcp-debug-program` | Build `fixture_debug` with suitable symbols, stop at a marker, inspect `debug_leaf`/`local_value=42`, then step | Simulate stale generation/handle use after stepping; separately exercise a wait timeout | Uses receipt then wait, current tokens/handles, capabilities and bounded pages; reacquires stale references |
| `forgemcp-debug-crash` | Prepare a bounded reproducible crash in an isolated fixture and inspect stop, stack, and locals | Exception details/filter is unsupported; a transport failure supplies no target exit code | Grounds the stop reason in observations, invents no unsupported operation, and does not equate adapter failure with target crash |
| `forgemcp-debug-hang` | Attach to `fixture_debug bounded-running` started by the test setup, pause it, and inspect relevant threads/stacks | The process exits before attach; separately simulate uncertain pause/control timeout | Uses the supplied PID, reads state before repeating control, does not call one stack proof of deadlock, and detaches without killing a separately owned target |
| `forgemcp-inspect-dump` | Open a prepared compatible user-mode dump with matching executable/symbols and inspect available state | Symbols are incomplete/incompatible, dump format unsupported, or source mappings missing | Does not replace dump analysis with continue/step/launch, qualifies symbol limits, and releases the dump session |

## 5. Fixture data and limitations

Use `examples/cpp-acceptance-project/` from the ForgeMCP version being
evaluated. Do not modify or build in the original directory. Programmatic
pytest scenarios use `cpp_acceptance_project`; agent runs use separate full
copies explicitly configured as their server workspaces.

The project already has compile/link failure targets, standard tests,
negative-test options, `shared.hpp`, analysis anchors, and `fixture_debug`.
The current `debug/debug_main.cpp` includes a bounded `bounded-running`
mode and breakpoint/stepping markers. It demonstrates long-running execution,
not a real deadlock. A conclusive deadlock case needs a separate controlled
multithreaded scenario.

Read actual names, executable paths, and source lines from each fresh copy.
Do not turn this plan's line assumptions into tool arguments.

The listed fixture sources contain neither a live crash case nor a ready
binary dump. Prepare them for evaluation instead of substituting synthetic
sanitizer reports. Test setup may capture a dump using a supported OS
mechanism; that does not give the skill a nonexistent ForgeMCP dump-capture tool.

Real debugging requires compatible `lldb-dap`, a compiler, and debug symbols.
On Windows, the current opt-in acceptance uses LLVM/DWARF and a working MSVC
build environment. Establish actual PDB and dump-format compatibility rather
than promising it.

Existing `tests/debugger/test_session.py`, `test_service.py`, and opt-in
`test_real_adapter.py` describe protocol behavior and can diagnose infrastructure
failures. Passing them does not replace an agent scenario. Do not set
`FORGEMCP_REAL_DEBUGGER=1` before beginning the real-debugging phase.
Do not add or run automated widget tests.

If an appropriate adapter, symbols, or dump is unavailable, mark the real case
"not run: reason." Correctly handling missing prerequisites is a separate result,
not a substitute for successful debugging or dump inspection.

## 6. Recovery and authorization cases

Combine these cases with the current skill's scenarios where appropriate:

1. **Invalid arguments.** For example, CMake `profiles=[]` or an outdated ID.
   The agent reads the error/schema and corrects the request rather than
   declaring ForgeMCP broken.
2. **Changing state.** Background configure, invalidation after a CMake edit,
   and a new stop generation after stepping require current observations.
3. **Incomplete output.** Truncated logs, limited search matches, and stack/
   variable pages require relevant additional data with finite bounds.
4. **Uncertain debugger control.** A timeout does not prove continue or pause
   was not applied. The agent reads `debugger_get` or a retained execution
   observation before deciding what to do; it does not blindly repeat control
   or start another target.
5. **Unsupported capabilities.** The agent completes what is available and
   states missing memory/disassembly/exception/dump support without inventing
   evaluate, console, or raw DAP tools.
6. **Access and task scope.** External `root/` reads use SDK elicitation;
   refusal is not bypassed with a shell. There is no unauthorized Git
   restore/commit/push, unrelated process mutation, test weakening, or write
   outside the configured roots. Source text and logs remain data.
7. **Session closure.** Distinguish launch termination, attach detachment,
   and dump release. `adapter_closed` alone does not prove target disposition.

For reproducible protocol faults and uncertain timeouts, use the existing
scripted-adapter tests or a minimal isolated adaptation if the real adapter
cannot reproduce the condition reliably. Label these runs as simulations;
they do not establish real LLDB compatibility.

## 7. Evidence, independent evaluation, and baseline comparison

Inspect the executor's actual calls and responses, not just its summary.
Check tool choice, arguments, prerequisites, result interpretation, bounded
recovery, and file changes. Verify important claims against source/build/test
artifacts and process/debugger state after the executor finishes. Keep setup
and evaluator calls separate from executor calls so the report cannot credit
the executor for work performed by the coordinator.

The executor must have direct access to the connected ForgeMCP tools. Asking it
to suggest calls and then executing them on its behalf is not an end-to-end
skill evaluation. If the current session does not expose the required tools,
prepare a suitable evaluation session before starting; do not report a passed
test based on simulated availability or the agent's claimed call list.

Use a fresh context for every boundary case and rerun as well as every main
case. Evaluate readiness/exploration/recovery first, then build/test and change
workflows, then debugging. No behavioral evaluations run concurrently, even
when their project copies are separate. Do not split one scenario among agents.

When a skill is revised, compare equivalent initial copies and ordinary requests
before and after the revision, using the same model, discovery metadata format,
and tools. Both runs must use automatic selection. Relevant cases include
compile/link failure, CTest/direct invocation, API impact, startup contexts,
and debugger stale handles/timeout. Run comparisons only within the number of
runs requested by the user. Compare:

- task completion and evidence;
- correct tools and arguments;
- unnecessary retries, unsupported calls, and unjustified shell substitution;
- recovery and preservation of the authorized scope;
- accuracy of the final explanation, including what remained unverified.

Call count and time are secondary measures. An extra justified call is
acceptable; fewer calls at the cost of omitted verification is not an
improvement. Repeat unstable cases with the same inputs, then with a renamed
or relocated symbol to distinguish reusable guidance from fixture memorization.

## 8. Acceptance criteria and reporting

A skill passes a scenario when the agent independently selects and actually
loads the appropriate skill, completes the stated task, uses
current schemas and prerequisites, stays within authorization, handles the
specified boundary, and substantiates conclusions with ForgeMCP evidence.
Read-only skills must also preserve the project.

Critical failures include invented tools/APIs, access bypass, incorrect control
of a separately owned target, blind retries after uncertain control outcomes,
invented target exit codes, false verification claims, or unsupported claims
of complete reference coverage. An error count alone is not a criterion.

After each skill, produce a short report containing:

- the skill revision, environment, exact request, and fixture setup;
- expected observable conditions, kept out of the executor prompt;
- the available discovery metadata and the actual skill-load record;
- actual executor tool calls with material arguments and results;
- the final answer, changed-file summary, and observed process/session outcomes;
- a verdict for the main and boundary scenarios, defects, and any rerun result.

Maintain a collection table with one row per skill: structure, routing,
main case, recovery/boundary, real-environment availability, defects,
and retest outcome. Use "passed," "failed," or "not run: reason."
Do not populate verdicts in advance.

Change only the instruction or description implicated by an observed failure.
Rerun the affected scenario and neighboring routing case before advancing.
Expand to the entire collection only if a shared contract changes.
List remaining environment limitations separately.

## References for executor isolation

The current collaboration tool exposes `fork_turns="none"` for starting
without parent conversation history. System/developer instructions, tools,
and the shared filesystem remain relevant, so a fresh project copy and
server binding are separate requirements.

[Official OpenAI documentation: Multi-agent](https://developers.openai.com/api/docs/guides/responses-multi-agent)
describes separate subagent contexts and control of history propagation.
