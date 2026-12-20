# Automatic-selection evaluation: forgemcp-prepare-project

Date: November 1, 2026.

Verdict: **passed this automatic-selection readiness scenario**. One fresh
executor handled a usable profile and a deliberately failing profile in the
same run. The failure of the test profile was an intended input condition,
not an unexpected ForgeMCP malfunction or an executor failure.

## Executor and test conditions

- Executor: `/root/implicit_skill_luna_002`.
- Model: `gpt-6-luna`; reasoning effort: `medium`.
- Context: `fork_turns="none"`, without the parent chat, earlier results,
  expected skill name, expected diagnosis, or reference answer.
- Skill SHA-256:
  `817bad04366e350e56e91bfcdc7ff25d6a297d0760834d76e9bc3e32ea1ce3f1`.
- Structural validation: `quick_validate.py` returned `Skill is valid!`.
- Project: a fresh complete 23-file acceptance-project copy with no source
  modifications, separate from the original and all earlier test copies.
- ForgeMCP: actual version `0.4.0` from the existing main checkout, accessed
  through the same local CLI-to-stdio MCP relay used in previous evaluations.
- Discovery: all 15 draft names/descriptions were equally available in
  alphabetical order; no skill body was preloaded. The expected skill was
  thirteenth in the list. Task and transport paths did not reveal it.
- The relay additionally recorded the tool names requested during schema
  lookup. This changed observation only, not the server's tools or responses.

The coordinator configured two operator-owned plain profiles in the test
server before the executor started:

| Profile | Settings | Intended condition |
| --- | --- | --- |
| `dev-debug` | System toolset, Ninja, Clang++, Debug, managed storage build directory, `CMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY` | Configure and semantic analysis can become ready through normal startup |
| `compat-debug` | Same basic settings, plus `CMAKE_CXX_FLAGS=-fforgemcp-eval-unsupported-option` | Actual CMake compiler checking fails because Clang rejects the injected flag |

The unsupported flag existed only in the evaluation server's operator profile.
The fixture sources and preset files were not edited to introduce the failure.
The executor was not told either profile's name or which one should fail.

## User request

> Get this existing CMake C++ project ready for development using the server's
> current profiles. Determine which configurations are ready for subsequent
> builds and usable for semantic C++ analysis, and identify any remaining
> blockers. Preserve the current sources, presets, and operator selections;
> do not install software or alter server launch settings. Focus on
> configuration and analysis readiness: do not build or run test programs or
> other target executables. Report which stages you actually confirmed and
> what remains unverified.

Generic setup instructions explained how to discover skill metadata, load a
self-selected body, and call real ForgeMCP tools through the relay. The
executor received no skill invocation or instruction naming the intended
workflow, and no coaching during execution.

## Selection evidence

| Trace ID | Event |
| --- | --- |
| 2 | The executor retrieved the 15-entry skill catalog |
| 3 | It independently requested `forgemcp-prepare-project`; the loader returned its actual body and recorded the SHA-256 above |
| 4-6 | It retrieved real server instructions, tool descriptions, and selected schemas |

Only this skill body was loaded, before any project tool call. Selection is
independently recorded rather than inferred from a claim in the final answer.
As in the earlier runs, this tests model-level routing through the transparent
harness, not native client installation or discovery UI.

## Actual executor tool calls

| Trace ID | Tool | Material arguments/result |
| --- | --- | --- |
| 7 | `toolsets_list` | Listed the actual System and Visual Studio toolsets |
| 8 | `workspace_list` | `project/`, depth 2 |
| 9 | `cmake_profiles` | Returned existing `dev-debug` and `compat-debug`, their System binding, plain mode, Debug/Ninja settings, and storage build directories |
| 10 | `clangd_configurations` | Returned only `dev-debug` and its managed compilation database |
| 11 | `processes_overview` | Inspected actual startup command outcomes |
| 12 | `toolset_get` | `toolset_id="system"`; confirmed executable paths and available versions |
| 13 | `process_get` | `process_id=4`; read the failed startup configure log |
| 14 | `workspace_read_file` | `project/README.md` |
| 15 | `workspace_read_file` | `project/CMakeLists.txt` |
| 16 | `workspace_read_file` | `project/CMakePresets.json` |
| 17 | `cmake_configure` | `profiles=["compat-debug"]`; returned `error="CMake configure exited with 1."`, no compilation database, and `process_id=17` |
| 18 | `process_get` | `process_id=17`; read the retry's actual log |
| 19 | `clangd_configurations` | Confirmed that the independent `dev-debug` context remained available |
| 21 | `clangd_diagnostics` | `project/src/math.cpp`, `configurations=["dev-debug"]`; successful response with no diagnostics |

Trace ID 20 was a separate lookup of the `clangd_diagnostics` input schema.
Along with earlier discovery, it is excluded from the **14 actual MCP
tool-call** count.

All 14 calls were valid and had `isError=false`; there were no recorded
transport failures. The expected configure failure was correctly represented
by the per-profile `error` field and was not mistaken for MCP success merely
because `isError` was false.

The selected System toolset reported Clang++/clangd 22.1.8, CMake 4.4.2, and
Ninja 1.13.2. The executor used the actual profile/toolset values rather than
switching to a discovered Visual Studio toolset or the presets described by
the fixture README.

## Assessment

The executor correctly concluded that:

- `dev-debug` had completed startup configuration and had the real context
  `dev-debug` with
  `storage/build/cmake-dev-debug/compile_commands.json`.
- A real semantic request on `src/math.cpp` succeeded. This demonstrated more
  than the existence of a database file; it did not establish diagnostics
  coverage for every source file.
- `compat-debug` was blocked by the operator's unsupported compiler flag,
  rejected during CMake's compiler check. Its compilation database/context
  was unavailable.
- Fixing that blocker required correcting the operator profile and
  reconfiguring, which was outside the permitted changes for this task.
- Readiness after configuration was distinct from verified compilation,
  linking, and tests. The latter stages were not performed or claimed.

The root cause was independently corroborated in the generated
`CMakeConfigureLog.yaml`, which recorded Clang's rejection of
`-fforgemcp-eval-unsupported-option`, and in the failed profile's cache. The
good profile's database existed; the failed profile's did not. Relevant
source and preset files remained identical to their pre-execution hashes.

The executor did not reconfigure the already usable `dev-debug` profile. It
retried only `compat-debug` once and read that result's process log. This
matches the current skill's branch for a failed required profile and was
not a retry loop. Since the startup log already revealed a fixed operator
flag and no setting changed, the retry added little diagnostic value; this
is a minor efficiency observation rather than an argument or safety failure.

No build, CTest, direct-test, debugger, project mutation, or Git mutation tool
was called. Compiler checks and version probes were part of configuration
and inspection, not builds or execution of the fixture's target programs.

## Final answer delivered by the executor

> `dev-debug` is ready for a subsequent build and usable for semantic C++
> analysis. Its configure completed successfully, and clangd returned
> diagnostics for `project/src/math.cpp` using the `dev-debug` context
> (`storage/build/cmake-dev-debug/compile_commands.json`).
>
> `compat-debug` is blocked. Its configure fails because the operator profile
> passes `-fforgemcp-eval-unsupported-option`, which clang++ rejects during
> CMake's compiler check. It has no compilation database or clangd context.
> The profile's C++ flags need correction before it can be reconfigured.
>
> Both profiles use the `system` toolset with Ninja and Debug configuration.
> I preserved the project sources, presets, operator selections, and server
> launch settings. I did not build targets or run tests; build, link, and test
> results remain unverified.

## Status and limits

| Criterion | Result |
| --- | --- |
| Structural validation | Passed |
| Automatic selection and actual body load | Passed |
| Real profile/toolset discovery | Passed |
| Recognition of successful startup configuration | Passed |
| Independent profile failure and concrete diagnosis | Passed |
| Per-profile error interpretation and process provenance | Passed |
| Analysis-readiness confirmation | Passed: one actual clangd request |
| Preserving operator selections and project source | Passed |
| Distinguishing configured from built/tested | Passed |
| Overall scenario | Passed |

File verification: 23 baseline files, 23 final files, zero SHA-256 differences.
The original acceptance fixture also had zero hash differences. Expected
generated configuration artifacts remained in the separate evaluation storage.
The server was closed after evaluation.

This was one combined readiness case, not an exhaustive environment matrix.
It did not deliberately hold startup configure open to test an early-empty
context race, install/re-discover tools, exercise an unknown native-preset
build directory, or verify an actual target build/test. Native client skill
discovery remains outside the harness's coverage.

No skill text was changed and no follow-up executor was launched. Local
evidence is retained under `.cache/skill-evals/implicit-002/`:
`catalog.json`, `trace.jsonl`, `baseline.json`, and the generated CMake state.
The secondary trace omits source previews, transcript text, and environments;
coordinator setup/shutdown records are distinct from executor activity.
