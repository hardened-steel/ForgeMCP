# ResourceService interface proposal

This document preserves the original design and interface sketches. The
[implemented architecture](../architecture.md#resource-management) and
[operator guide](../../README.md#resource-management-for-builds-and-clangd)
describe current behavior. The Python contracts live in
[`src/forgemcp/resources/`](../../src/forgemcp/resources/). The sketches
[resource_service.pyi](resource_service.pyi) and [os_resources.pyi](os_resources.pyi)
are historical design material and are outside the installed package.

## Decision

CMake, CTest and clangd share one admission budget per server runtime. They
keep ownership of their operations. ProcessService remains the sole launcher.
The OS adapter does what the current host permits, and reports what it actually
applied. A separate jobserver controls cooperative build parallelism. Capping
memory, limiting CPU and controlling the number of compilations solve different
problems and can be used together.

```text
CMakeService ──┐                         ServerRuntime.state_snapshot()
               ├─ reserve / snapshot ── ResourceService ── read-only snapshot
ClangdService ─┘                             │
       │                                     │ sample / prepare / jobserver
       └─ typed ToolSpec + Permit            ▼
                      │             ResourcePlatform
                      ▼               ├─ WindowsPlatform
                ProcessService        └─ LinuxPlatform
                      │                      │
                      └─ Permit.launch ── ProcessGroup + optional Jobserver
```

| Owner | Interface | Owns |
|---|---|---|
| `server.py` | `ResourcePolicy`, concrete platform, runtime lifetime | Operator settings, wiring and shutdown order |
| `ResourceService` | `reserve`, `snapshot`, `wait_for_change` | Admission, headroom, worker counts, monitor, requested vs verified controls |
| CMake and clangd | `Request`, `ExecutionPlan`, `AnalysisBudget` | Selection, command semantics, locking, idle eviction, progress and errors |
| ToolSpec and ProcessService | `Permit.launch`, `ProcessGroup.placement`, `bind`, `terminate` | Argument construction, actual spawn, process ID, streams, cancellation and reaping |
| Windows/Linux adapter | `ResourcePlatform`, `ProcessGroup`, `Jobserver` | Device and OS APIs, native handles, counters and token transport |

Place the implementation in `src/forgemcp/resources/` with `service.py`,
`errors.py`, `windows.py`, `linux.py` and shared native contracts. Keep native
process creation inside `process/`. The two stubs group declarations by consumer
for review. Defer native imports to their OS. No plugin registry or callbacks
into feature services are needed.

## Wiring and compatibility

In `create_runtime`, choose `WindowsPlatform()` or
`LinuxPlatform(delegated_root=...)` and inject it into
`ResourceService(policy, platform)`. Inject the service into CMake and clangd.
A process gets a single permit through its existing typed ToolSpec. ProcessService
requires no back reference to CMake, clangd or the budget manager. Keep the
existing public server factory compatible via optional operator settings.

- **off** preserves existing commands, startup behavior and process cleanup.
- **observe** records host and process samples without changing scheduling,
  environment, placement or clangd residency. Use this to establish estimates.
- **manage** applies admission, worker ceilings and configured native controls.
  Start opt-in. Unsupported hosts use portable psutil estimates and fixed counts
  for verified runners, with no native containment claim. Reject required controls
  in an incompatible mode or on an incompatible host.

Initialize once on first lifespan entry before discovery and startup configure.
On last exit, stop admission and wake waiters, cancel startup work, then close
debugger, clangd and processes. Close ResourceService last, including after
partial initialization. Keep pressure monitoring and group cleanup available
until the last process is reaped. Stdio and the admin SDK client share the
runtime's view. The Hub is a separate process and owns no budgets.

Expose the **cached** snapshot to the existing admin state reader. Project only
aggregate numbers, sanitized reason codes and ForgeMCP process IDs. Do not send
OS handles, endpoints, environments, cgroup paths or other processes' details.
A future public MCP surface would go through the module's single
`register(mcp, apps, complete)`. The proposed API is internal.
Keep at most 32 completed summaries in `recent` in completion order. They
carry final peaks and enforcement status, with zero remaining reservations.
An unresolved descendant stays in `active` until reconciled.

### One policy, two native control sets

This example shows a **single** entry of `ResourcePolicy.work`. The values
illustrate the units and are not calibrated limits. The operator requires a
worker bound on either OS. Native memory controls are optional in this example.

```python
from os_resources import CpuCap, LinuxLimits, WindowsLimits
from resource_service import WorkPolicy

GIB = 1024**3
build_policy = WorkPolicy(
    kind="build",
    base_bytes=GIB,
    worker_bytes=3 * GIB // 2,
    max_workers=8,
    require_worker_bound=True,
    windows=WindowsLimits(
        cpu=CpuCap(rate=7500),
        notify_commit_bytes=8 * GIB,
        job_commit_bytes=12 * GIB,
    ),
    linux=LinuxLimits(
        cpu_quota_us=400_000,
        cpu_period_us=100_000,
        memory_high_bytes=8 * GIB,
        memory_max_bytes=12 * GIB,
    ),
)
```

For a mandatory native ceiling, specify `required_windows=frozenset({"job_commit"})`
and `required_linux=frozenset({"memory_max"})`. Either choice requires verified
tree placement before the target runs. `require_from_creation=True` additionally
rules out gated placement. All three opt-in booleans on the policies default
to false. Required sets default to empty. Native fields default to unset except
the Linux CPU period (100,000 µs) and the empty device list.

## Call sequence

### Reserve once per native command

`reserve` makes an immediate decision on the event loop. There is no await
between checking and booking capacity. The synchronous context owns a reservation
until ProcessService claims it. An exception, early return or cancellation before
claim frees it. A claimed permit belongs to the process lifetime even if the
outer scope exits. Reuse is an error.

```python
# Inside the selected profile/preset loop, with an absolute admission deadline.
while True:
    async with self.operation_lock:
        with self.resources.reserve(request) as decision:
            if isinstance(decision, Permit):
                # Abbreviated, inside the existing begin_build / finish_build interval.
                command = await methods["build"](
                    self.project_root,
                    build_directory,
                    preset=preset,
                    configuration=configuration,
                    targets=targets,
                    parallel=parallel,
                    timeout=timeout,
                    on_progress=report_status,
                    permit=decision,
                )
                break
            revision = decision.revision
    await self.resources.wait_for_change(revision, deadline=deadline)
```

The example shows lock boundaries. Keep the existing per-profile exception
handling and progress in the handler. Replace the manual release in
`finish_build` if adopting the outer `async with`. Validate the selection again
after waiting. Reserve **before** clearing a tree, invalidating a generation or
calling `begin_build`. Denial must leave the last confirmed state untouched.
An admitted configure that later fails after cleanup follows today's partial
mutation and freshness rules.

`wait_for_change` checks the current revision before sleeping to avoid lost
wakeups. It returns on a newer sample, release or relevant policy change.
Use a single absolute loop-time deadline across retries, including contention.
Never wait for budget while holding a Workspace, clangd, CMake or process-record
lock. A bounded admission wait is separate from the existing child timeout.
For explicit analysis the existing end-to-end deadline includes all waiting.

### Carry the decision to the process

Extend the typed `configure`, `build`, `test`, clangd `connect` methods and
`ProcessService.launch` with a keyword-only `permit: Permit | None = None`.
Direct test execution passes it straight to ProcessService. The caller's
`parallel` is an upper bound. Only the typed tool method renders worker flags.

| Plan | Action |
|---|---|
| `unchanged` | Preserve caller options and inherited environment in off/observe. Worker counts are estimates when the native default is unknown. |
| `fixed` | Emit one explicit `--parallel N` for a supported build or CTest. Retain the reservation to process exit. |
| `jobserver` | Omit explicit parallel flags, install a private pool on the child and resize within the ceiling. |
| `clangd` | Set `-j=N` at process start. Keep background indexing configurable. Resize by changing future launches or residency. |
| `single` | Budget a whole configure or direct test process tree. Its internal parallelism is unknown. |

1. ProcessService validates working roots, constructs the final private child
   environment and allocates its stable process ID. Enter
   `permit.launch(process_id, child_env)` using an `AsyncExitStack`. That entry
   atomically claims the booking, validates freshness, prepares the native group
   and optionally configures the jobserver. No capacity wait occurs here.
2. ProcessService consumes the borrowed `placement` and creates the child.
   With no managed group, preserve the current Windows job for cleanup. With a
   managed Windows group, reuse its job for kill-on-close and accounting.
   Exactly one component owns each handle. A failed preflight launches nothing.
3. Record the process immediately after spawn. Bind using PID **and OS creation
   time**. Transfer the stack to the session before publishing it. A short-lived
   child can exit before binding. Retain its status and report incomplete coverage.
   After any spawn, preserve process provenance even if setup then fails.
4. The monitor samples groups and may update optional controls or token targets.
   Serialize native updates with teardown, without holding the admission lock
   across native operations. Discard samples from an earlier group generation.
5. On cancellation, timeout or setup failure after spawn, ProcessService alone
   terminates the owned tree and reaps it. Keep the existing stream drain and
   descendant fallback. Capture final accounting before handle disposal. Release
   the stack once in shielded cleanup. If descendants survive, retain a degraded
   charge and report it until exit is confirmed. Never signal unrelated PIDs.

The launch context stays open as long as a clangd session lives, independently
of individual LSP requests. Exclude developer-owned attach targets, the Hub,
debugger control, Git, probes and read-only inspections from heavy-work admission.
They still affect available system memory. Observation must remain responsive
while a build waits.

## OS capabilities and guarantees

`probe()` reports availability per control at startup. Recheck when preparing a
group. Permissions, parent restrictions and runtime versions can change.
`Enforcement` reports the verified placement, scoped results and readable
effective settings for **one** tree. Never infer enforcement from the OS name.
Keep requested settings in the immutable policy. Absent controls default to
unmanaged. Zero is a valid swap limit. `None` on a measurement means unknown,
and `"unlimited"` means no finite bound was found in the visible hierarchy.

| Capability | Windows | Linux |
|---|---|---|
| System headroom | Physical available, remaining system commit, enclosing job headroom when queryable | MemAvailable and the minimum remaining headroom across visible finite ancestor limits, including containers and WSL |
| Early pressure | Low/high memory notifications, job threshold messages via completion port | Host and cgroup PSI for memory, CPU and I/O, deltas of memory.events and cpu.stat |
| Tree membership | One owned Job Object, nested where allowed, no breakaway requested | Private leaf in a delegated cgroup v2 subtree, only enabled controllers |
| Memory controls | Per-job and per-process commit ceilings, high commit notification | memory.high, memory.max, memory.swap.max, memory.oom.group and optional memory.reclaim |
| CPU policy | Select one of hard cap, weight or min/max rate. Affinity and job priority where supported | cpu.max quota/period, cpu.weight, cpuset.cpus constrained by effective parent set, optional nice |
| Laptop and I/O | Root-process EcoQoS hint and cumulative I/O notifications | io.weight and per-device io.max bytes/s and IOPS where supported |
| Fork pressure | Active process count | pids.max counts tasks including threads |
| Accounting | Job CPU time, I/O, active processes, peak job commit, current commit when available | cpu.stat, io.stat, memory.current/peak, pids.current, OOM counters |
| Termination | Explicit job termination or kill-on-close | cgroup.kill where available, then wait for the leaf to empty |
| Cooperative jobs | Private named semaphore | Private FIFO with restricted permissions |

Windows commit, Linux cgroup memory charges including cache, and estimated RSS
have distinct meanings. `Usage.basis` must accompany every current and peak
value. Root RSS alone misses compiler descendants. Summed RSS can count shared
pages more than once. Windows notification thresholds do not provide Linux
memory.high throttling. Linux task limits differ from Windows process limits.
CPU weights express relative preference, and their numeric scales differ.
Windows job I/O rate enforcement is unsupported on current Windows versions.
Never turn an unavailable control into a misleading equivalent.

**Strict coverage.** For required tree limits, configure and verify the empty
group first. Windows can pass `PROC_THREAD_ATTRIBUTE_JOB_LIST` at creation.
Linux can launch into a leaf using `clone3(CLONE_INTO_CGROUP)` or gate a trusted
launcher until membership is verified before it executes the target. These
paths require process-module support beyond the current asyncio spawn. Disable
a strict path if that support is unavailable. Ordinary spawn followed by
assignment has a race with child creation and must report `late_attach`.
Require `from_creation` if even trusted launcher startup must be accounted for.
A native group manages resources within its membership, without providing a
security sandbox.

**Optional controls.** Never modify the caller's job or parent cgroup. Discover
the actual mount, namespace and delegation, verify the operator's directory,
and create only private leaves. Without delegation, read visible limits and PSI
where possible and use bounded process-tree samples. Never request elevation.
Handle missing controller files, denied nested jobs, restricted cpusets and
unsupported power hints separately. Verify settings after a partial update,
report each shortfall and keep other working controls. Avoid lowering a hard
memory ceiling under an active workload. Use proactive reclaim only for
operator-enabled idle Linux workloads and measure the result next cycle.

## Admission and feedback

Use bytes, seconds from a monotonic clock, normalized fractions in [0, 1] and
CPU capacity in cores, allowing fractions. Policy keys are workload kinds.
Require unique entries, finite positive intervals and worker caps, a freshness
window longer than the sampling interval and nonnegative reserves. Validate
per-OS ranges and the presence of requested mandatory controls. Check that
`memory_high_bytes <= memory_max_bytes` when both are set. Reject unsupported
combinations before any side effects. Keep task keys bounded, internal and
independent of native filenames, arguments and credentials.

On each timer or pressure wakeup, sample outside feature locks. Use bounded
off-loop native waits and return immutable data to the asyncio owner. Coalesce
events. Reconcile from counters periodically even when native notifications
are enabled. Publish one coherent revision after adjustments.

1. Compute physical headroom as available RAM minus the operator reserve.
   On Windows also compute (CommitLimit − CommitTotal) × PageSize minus the
   commit reserve. Include observable shared parent job headroom. On Linux
   consider each visible ancestor's own max minus its own current charge and
   the corresponding high watermark as a policy threshold. Do not count
   swap as available RAM. Use the tightest applicable shared bound. Separately
   check a candidate tree against its own native ceilings.
2. Subtract outstanding growth once. Before launch, reserve
   `base_bytes + workers × worker_bytes` for the whole new tree. For a live
   tree retain only estimated growth beyond already charged use in each
   matching accounting domain. With incompatible or missing counters leave
   the estimate conservatively reserved. Never deduct all of a live process's
   measured memory from host availability a second time.
3. For an eligible runner with positive worker cost, compute
   `floor((remaining_bytes - base_bytes) / worker_bytes)`. Intersect with
   free worker slots, per-kind cap and the caller's upper bound. A zero result
   defers launch. A single-process estimate with no variable cost still needs
   its entire base and one slot. Track CPU quota and affinity separately from
   a user-specified worker ceiling.
4. For example, with 14 GiB available, a 6 GiB reserve, 1 GiB of outstanding
   growth, 1 GiB base and 1.5 GiB per worker, at most **four** new workers
   fit before other ceilings. A simultaneous second reservation observes the
   first booking immediately, even before the next OS sample.
5. Under pressure, stop increasing concurrency, reduce dynamic targets and
   lower the idle clangd budget. At a critical threshold, defer heavy starts
   and target one worker per running jobserver. Native low-memory signals,
   sustained memory stalls and OOM events override a reassuring free-byte
   count. With stale host data freeze growth and defer managed starts until
   refresh or deadline. Missing optional sensors degrade only their controls.
6. Resume growth one worker at a time after the recovery margin holds for the
   configured period. Book increases before issuing tokens. Keep reductions
   charged until tokens are recovered. Use measured per-kind peaks to tune
   estimates, segregating memory accounting bases and excluding partial samples.

The worker ceiling covers scheduled units. A nested compiler, linker, custom
target or test may spawn more processes. An abrupt memory spike can outpace
feedback. Hard native ceilings are explicit operator choices because they can
cause allocation failures or OOM kills. Never automatically repeat a command.

## Build control is independent of containment

Use `BuildRunner` only for a build. Determine the actual runner from the
selected tree and toolset. A generator name alone cannot establish executable
identity, version or preset behavior. An inherited external jobserver belongs
to its creator. Never resize it or rewrite global environment state.

| Verified invocation | Plan |
|---|---|
| Ninja 1.13+ or GNU Make 4.4+ with compatible arguments and environment | Private jobserver on a supported platform |
| Older Ninja or GNU Make, competing preset jobs, unverified native jobserver support | Explicit fixed count through CMake when supported |
| Existing upstream pool | Preserve it if policy permits external scheduling, otherwise reject conflicting management before launch |
| MSBuild | Fixed project count where supported. Account separately for compiler-level parallelism such as MSVC /MP |
| CTest | Fixed parallelism per invocation. Isolate direct test executables from CTest worker assumptions |
| Unknown generator | Report missing worker control. Apply only verified tree limits or defer if a worker bound is required |

For private pools, exclude conflicting `--parallel`, `-j`, preset `jobs` and
`CMAKE_BUILD_PARALLEL_LEVEL`. Resolve conflicts **before** constructing argv.
If the final environment differs from the verified plan, reject launch rather
than silently starting an uncapped build. No project preset may select a FIFO
or semaphore managed by the server. Use random private names, user-only access,
and no inherited administrative handles. Skip legacy descriptor-based pipes
in this design. POSIX Ninja requires FIFO.

One top-level build owns one implicit slot plus N−1 tokens. A target of one
leaves zero additional tokens. `Slots.issued` counts all unrecovered slots,
including available tokens and the implicit slot. It does not measure active
workers. Example after shrinking from four to one, target can be 1 while
issued is still 4. Reconcile nonblocking until returned tokens are withdrawn.
Never block the monitor on a compiler, reclaim the implicit slot mid-command
or refund another build's tokens. Fix a repeated resize to the same target
by continuing reconciliation without issuing duplicates. Keep endpoints alive
through descendant cleanup. Treat unexpected runner behavior as loss of
cooperative control. A preflight alone cannot prove token consumption.

## Clangd residency

Retain CMake's catalog independently of `RunningSession` objects. In manage
mode, lazily start selected sessions. The existing `AsyncExitStack` of each
session owns the connection, whose ProcessSession owns the permit. Keep
the existing eager lifecycle in off and observe modes.

- Read `snapshot().analysis` before scheduling. Limit both session creation and
  analysis fan-out in `collect` and `analyze_files`. Pin sessions through
  didClose and protocol cleanup. Idle here means no in-flight user request.
  Background indexing still counts toward the resident memory budget.
- With four selected configurations and two resident slots, process two waves.
  Evict least recently used unpinned sessions as needed before the next wave.
  Observe the common deadline. Preserve input order for grouping and all-or-error
  explicit analysis. A provider failure must preserve a completed Workspace edit.
- Clangd owns a single housekeeping task that observes revisions with
  `wait_for_change`, then under its lock rechecks generation, activity and idle
  age before closing a candidate. The resource monitor never enters clangd.
  An idle candidate being kept warm may instead receive one
  `request_idle_reclaim(connection.process_id)` hint per idle interval. Accept
  only a live owned clangd registration and a configured Linux
  `idle_reclaim_bytes`. A true return means queued. Coalesce hints, drop
  obsolete registrations and treat recovery of bytes as uncertain.
  If a new session is deferred while holding feature locks, unwind before any
  retry. For a provider already inside a mutation, skip enrichment on resource
  failure and always complete source invalidation and cleanup.
- Never evict an active request for ordinary memory pressure. Give new starts
  lower priority than completing already admitted work. Preserve version,
  fingerprint and database freshness checks after an eviction.
- When a waiting command needs slots held by idle sessions, reduce
  `keep_idle` on the next revision even if host RAM is plentiful. This lets
  clangd release the slots without requiring a new analysis request.

## Failures and verification

`Deferred` is temporary and starts no child. `ResourceError` carries a stable
reason, optional control and any assigned ForgeMCP process ID. Report which
operator setting is unavailable, the selected profile or configuration and the
admission deadline. Use existing CMake per-execution errors and clangd domain
errors. Preserve `process_get(process_id=...)` hints after launch. A cancellation
propagates after cleanup. Keep native diagnostics and full environments private.
Return the admission reservation immediately on preparation failure. A partial
or unverified mutation still follows its feature's recovery procedure.

Acceptance checks for the eventual implementation:

1. Drive simultaneous build and clangd reservations against one sample. Prove
   no oversubscription, lost wakeup, leaked permit or negative token count.
2. Cancel before claim, during native preparation, between spawn and bind,
   while shrinking a pool, and during shutdown. Verify exactly one close,
   valid process provenance and no surviving owned children.
3. Exercise Windows with a nested job denied and Linux without delegation.
   Require a strict limit, then make it optional. Expect preflight rejection
   followed by a visible downgrade. Check fast-exiting children and PID reuse.
4. Use the isolated `cpp_acceptance_project` with CMake and Ninja or GNU Make.
   Verify a 1 → 4 → 1 transition, conflicting flags, cancellation and pending
   token return. Verify CTest caps and continued access to process inspection.
5. Check four clangd contexts under a two-session cap, idle eviction, active
   pins, replacement on database change, Workspace provider failure and the
   existing eager startup tests with management disabled.
6. Simulate pressure and missing samples without exhausting host memory.
   Test stale readings, oscillation, unequal Windows commit and RAM headroom,
   and Linux parent limits tighter than a leaf. Verify admin snapshots stay
   bounded and contain no endpoints or command data.

One server cannot reserve capacity on behalf of another independent server.
Multiple instances see host pressure but can still admit work simultaneously.
Cross-instance arbitration would require shared reservations and crash recovery.
It is outside this interface and must not depend on the optional admin Hub.

## Platform references

- Windows [system memory counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information)
  and [memory notifications](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-creatememoryresourcenotification).
- Windows [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects),
  [creation attributes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute),
  [commit limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information),
  [thresholds](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_notification_limit_information_2),
  [CPU modes](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_cpu_rate_control_information),
  [power hints](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/ns-processthreadsapi-process_power_throttling_state)
  and [I/O limitations](https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-setioratecontrolinformationjobobject).
- Linux [cgroup v2 controllers and delegation](https://docs.kernel.org/admin-guide/cgroup-v2.html),
  [PSI](https://docs.kernel.org/accounting/psi.html) and
  [clone3 placement](https://man7.org/linux/man-pages/man2/clone.2.html).
- [Ninja jobserver](https://ninja-build.org/manual.html#ref_gnu_jobserver),
  [CMake parallel builds](https://cmake.org/cmake/help/latest/manual/cmake.1.html#build-a-project)
  and [MSBuild project parallelism](https://learn.microsoft.com/en-us/visualstudio/msbuild/building-multiple-projects-in-parallel-with-msbuild).
