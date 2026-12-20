# ForgeMCP skills

The [15 packaged skills](../src/forgemcp/skills/) are the source for the
server catalog and optional local installation. Starting with 0.5.2,
ForgeMCP publishes them through the MCP Python SDK's Skills extension. See the
[resource discovery check](evaluations/CODEX_INSTRUCTIONS.md) for the current
server instructions and the [earlier Codex report](evaluations/CODEX_NATIVE.md)
for the baseline without that guidance.

Each skill directory contains `SKILL.md` and declares its `forgemcp` MCP
dependency in `agents/openai.yaml`. The two Codex reports cover discovery
for all 15 skills and task execution for navigation and impact assessment.

## All skills

| Skill | When to use it | Example request | Expected result |
| --- | --- | --- | --- |
| [forgemcp-explore-cpp](../src/forgemcp/skills/forgemcp-explore-cpp/SKILL.md) | Navigate and explain existing C/C++ code | "Where is this result computed, and who calls this function?" | An explanation grounded in definitions, consumers, and source locations, with analysis coverage limits |
| [forgemcp-prepare-project](../src/forgemcp/skills/forgemcp-prepare-project/SKILL.md) | Prepare builds and semantic analysis | "Prepare this project for work through ForgeMCP." | Existing profiles and toolsets selected, with usable contexts or a concrete explanation of missing prerequisites |
| [forgemcp-fix-build](../src/forgemcp/skills/forgemcp-fix-build/SKILL.md) | Fix configure, compilation, or linking failures | "Fix the unresolved external in this target." | A reproduced failure, a root-cause fix, and the result of rebuilding |
| [forgemcp-fix-test](../src/forgemcp/skills/forgemcp-fix-test/SKILL.md) | Investigate and fix a failing registered test | "Fix this failing CTest test." | An initial reproduction, a fix, and a repeated behavioral check |
| [forgemcp-change-api](../src/forgemcp/skills/forgemcp-change-api/SKILL.md) | Rename an API, change a signature, and migrate consumers | "Add a parameter to this public method and update its callers." | Consistent declarations, definitions, consumers, and checks, with a stated compatibility scope |
| [forgemcp-add-feature](../src/forgemcp/skills/forgemcp-add-feature/SKILL.md) | Add behavior to an existing project | "Add a new operation to this library." | An implementation following project conventions, behavioral tests, and build/test results |
| [forgemcp-change-cmake](../src/forgemcp/skills/forgemcp-change-cmake/SKILL.md) | Change targets, dependencies, or CMake settings | "Add an executable and link the library to it." | CMake changes, a confirmed configuration, and checks of the relevant targets and tests |
| [forgemcp-check-configurations](../src/forgemcp/skills/forgemcp-check-configurations/SKILL.md) | Compare Debug/Release, presets, or available toolsets | "Why does this work only in Debug?" | Results compared across configurations that are actually available, with untested coverage stated explicitly |
| [forgemcp-restore-analysis](../src/forgemcp/skills/forgemcp-restore-analysis/SKILL.md) | Recover a missing or outdated clangd context | "clangd no longer sees the project after a CMake change." | An identified cause, restored required contexts, or an explanation of the missing dependency or setting |
| [forgemcp-assess-change-impact](../src/forgemcp/skills/forgemcp-assess-change-impact/SKILL.md) | Assess consequences before changing code | "What would changing this class affect?" | Confirmed consumers, possible risks, and a verification plan without independently modifying the project |
| [forgemcp-reproduce-test-case](../src/forgemcp/skills/forgemcp-reproduce-test-case/SKILL.md) | Run an already-built test executable with explicit arguments | "Reproduce this case using the supplied filter." | An exact invocation, result, and log, with differences from CTest's environment and semantics made explicit |
| [forgemcp-debug-program](../src/forgemcp/skills/forgemcp-debug-program/SKILL.md) | Launch a debugger, set breakpoints, and step through execution | "Stop in this function and show its local variables." | Observations at the intended stop, an execution sequence, and appropriate session closure or handoff |
| [forgemcp-debug-crash](../src/forgemcp/skills/forgemcp-debug-crash/SKILL.md) | Investigate a live crash or exception | "Find where and why this program crashes." | The stop reason, relevant threads, stack, and state, with facts separated from hypotheses |
| [forgemcp-debug-hang](../src/forgemcp/skills/forgemcp-debug-hang/SKILL.md) | Investigate a hang or long-running live process | "Find what this PID is waiting on." | Bounded thread and stack observations, an evidence-based explanation, and preservation of a separately owned process |
| [forgemcp-inspect-dump](../src/forgemcp/skills/forgemcp-inspect-dump/SKILL.md) | Inspect an existing user-mode dump | "Analyze this dump using the matching symbols." | Available dump state and conclusions qualified by format, symbol, and source compatibility |

## Distinguishing related workflows

- `prepare-project` establishes initial readiness; `restore-analysis` addresses
  a specific clangd availability problem. Both account for background startup configure.
- `explore-cpp` explains existing code; `assess-change-impact` evaluates a
  proposed change and stays read-only.
- `fix-build` repairs the build; `fix-test` repairs the behavior observed by a
  test. A test target that cannot compile first needs its build failure resolved.
- `fix-test` preserves CTest semantics; `reproduce-test-case` performs an exact
  direct invocation. Switching between them requires accounting for the
  environment, fixtures, and `WILL_FAIL`.
- `change-api` keeps an API and its consumers consistent; `add-feature` adds
  behavior. A real task may justify using both.
- `change-cmake` changes the build description; `check-configurations` compares
  selected existing profiles and outcomes without inventing a new matrix.
- `debug-program` investigates execution at selected stops; `debug-crash`
  gathers crash evidence; `debug-hang` investigates an unresponsive live target;
  `inspect-dump` examines a previously saved state.

## Important current ForgeMCP behavior

- CMake configure runs once in the background at startup. MCP is already
  available, and clangd contexts arrive as individual profiles complete.
- For CMake, omitting `profiles` or passing `null` selects all profiles;
  `profiles=[]` is an error. For clangd, empty `configurations` selects all
  available contexts.
- A CMake profile, a `toolset_id`, and a clangd configuration ID are distinct.
- Text search does not replace semantic navigation. Reference coverage depends
  on configurations and index state; there is no native rename tool.
- Debugging uses an explicitly selected LLDB-DAP toolset. It does not require
  CMake and does not rebuild the executable. Symbol compatibility depends on
  the toolchain.
- Execution commands require `debugger_wait` with their returned execution
  reference. A wait timeout leaves the target running. An uncertain control
  outcome requires reading state before deciding whether to repeat an action.
- Debugger handles belong to a session and inspection generation. Obtain them
  again after execution resumes. Do not invent addresses or frame identifiers.
- Closing a launch session terminates its target; closing an attach session
  detaches; closing a dump session releases analysis resources. A closed
  adapter alone does not confirm the target's disposition.
- Debugger commands are unavailable through the admin panel's command controls;
  use MCP tools.
- Git status and diff can support a task. These skills do not imply permission
  to commit, push, restore, or perform other Git mutations.

Formatting, clang-tidy, and standalone sanitizer skills are not included:
the Quality module is still planned in the version examined. Discovering the
Git module does not expand this collection into separate Git-management skills.

[VALIDATION_PLAN.md](VALIDATION_PLAN.md) describes the evaluation process.
Each scenario uses a fresh executor and project copy. The executor receives
an ordinary task without a hint identifying the expected skill. Check the
actual body read separately from the answer and the tools used. Only scenarios
recorded in an evaluation report have been run.
