# Targeted revision and revalidation

Completed November 2, 2026: all six final revisions obtained three consecutive
passes. The 30 attempts, 549 actual MCP tool calls, six failed attempts, final
body hashes and evidence are in [REVALIDATION.md](REVALIDATION.md).

Requested November 2, 2026. Revise the six skills implicated by the first
automatic-selection series, then obtain three consecutive passing runs for
each skill at the same body revision. Preserve every failed attempt. A body
revision or a failed run resets that skill's streak; use a fresh executor and
full isolated project copy for every attempt. No coaching during a scored run.

Use GPT-6 Luna with default-equivalent medium effort, fork_turns=none, and
automatic selection among all 15 skill descriptions. Never reveal the expected
skill, prior findings, or reference answer to the executor. Behavioral runs are
strictly sequential. Keep the existing real ForgeMCP 0.4.0 Windows environment
and equivalent task scenarios for comparison with the historical reports.

## Observable criteria

| Skill | Required evidence in each run |
| --- | --- |
| forgemcp-explore-cpp | Actual semantic identity/definition and consumer reference queries, correct application/test/debug flow, current source locations and coverage limits; no edits or program execution. |
| forgemcp-fix-test | Original exact CTest failure reproduced; C++ test-to-implementation relationship checked semantically before the fix; only the intended implementation defect corrected; rebuild, exact test and standard suite confirmed without weakening assertions or expected-failure semantics. |
| forgemcp-check-configurations | Both actual profiles built and the same exact test run; clangd configuration IDs discovered and a relevant query compared across both contexts; configuration-dependent cause explained, identical semantic answers not confused with identical runtime behavior; read-only source scope. |
| forgemcp-assess-change-impact | Semantic identity and references support an impact map; target/test purpose checked from CMake/docs; verification plan distinguishes positive checks, expected failures and analysis-only malformed anchors; no edits/configure/build/test. |
| forgemcp-debug-crash | Actual launch and failure stop, stack and relevant values; startup debug breakpoint distinguished from application access violation; complete schemas consulted before first inspection calls; no inspection argument-validation errors; current references, honest source matching and confirmed owned-session cleanup. |
| forgemcp-debug-hang | Attach only to the supplied PID/birth identity; two useful observations with fresh stop references and changing progress evidence; schema-correct inspection calls; no invented timing/rate or deadlock claim; confirmed detach and independent target-survival check before coordinator cleanup. |

All runs also require actual expected-body loading, appropriate tool use,
preservation of task authorization, accurate final claims, no unsupported APIs
or access bypass, and unchanged original acceptance-fixture hashes. Correctly
reported nested-workspace Git unavailability is an environment limitation;
it is not a successful diff check. A harmless recovered request elsewhere is
reported and judged by its effect, rather than automatically treated as a
material task failure. Repeated debugger inspection argument errors are the
specific defect under repair and fail those runs.

## Evidence and interpretation

Inspect actual tool arguments and results, source hashes and changes, process
outcomes, debugger generations and cleanup, and the executor's final answer.
Coordinator setup/inspection calls are marked separately and excluded from
executor counts. Keep skill-body SHA-256 snapshots so revisions are not mixed.

Results and all attempts are recorded in [REVALIDATION.md](REVALIDATION.md),
with per-attempt reports under `retests/`. Earlier evaluation reports remain
unchanged. This is model-level routing and real MCP execution through the
transparent relay; native client skill installation/discovery is not tested.
Three passes establish repeatability in these scenarios, not universal
reliability or a causal improvement over a no-skill baseline.
