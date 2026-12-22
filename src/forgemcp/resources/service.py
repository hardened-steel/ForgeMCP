"""One cooperative resource budget for builds, tests and language servers."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncGenerator, Generator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass, field, replace
import time

import psutil

from .errors import LaunchDeferred, ResourceError
from .models import (
    AnalysisBudget,
    Deferred,
    ExecutionPlan,
    Pressure,
    Request,
    ResizeFailure,
    ResourcePolicy,
    ResourceSnapshot,
    SlotChange,
    Work,
    WorkPolicy,
    WorkSnapshot,
)
from .os_resources import (
    Capability,
    Control,
    ControlResult,
    Limits,
    HostSample,
    Jobserver,
    LinuxPressure,
    ProcessGroup,
    ResourcePlatform,
    Usage,
    WindowsPressure,
)
from .policy import execution_plan, validate
from .portable import SampleGroup, check_controls


@dataclass(eq=False)
class Permit:  # pylint: disable=too-many-instance-attributes
    """Hold one admission until either launch fails or its process session drains."""

    service: ResourceService
    work: WorkPolicy
    plan: ExecutionPlan
    request: Request
    started: float = 0
    changes: deque[SlotChange] = field(default_factory=lambda: deque(maxlen=64))
    last_resize_failure: ResizeFailure | None = None
    admission_timer: asyncio.Timeout | None = None
    claimed: bool = False
    process_id: int | None = None
    group: ProcessGroup | None = None
    pool: Jobserver | None = None
    usage: Usage | None = None
    reclaim: bool = False
    sampling: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def workers(self) -> int:
        """Continue charging tokens in use during a pending reduction."""
        return self.pool.slots.issued if self.pool else self.plan.initial_workers

    @property
    def remaining(self) -> int:
        """Charge unobserved growth without subtracting current tree use twice."""
        used = 0
        if self.usage and not self.usage.partial:
            used = self.usage.current_bytes or 0
        return max(0, self.work.base_bytes + self.work.worker_bytes * self.workers - used)

    @property
    def elapsed(self) -> float:
        """Keep build timing on the same monotonic clock as resource sampling."""
        return time.monotonic() - self.started

    async def resize(self, target: int, pressure: Pressure) -> None:
        """Retain actual slot transitions, including delayed returns between admin refreshes."""
        assert self.pool is not None
        before = self.pool.slots
        after = await self.pool.resize(target)
        if before == after:
            return
        if after.target == before.target:
            reason = "returned"
        elif after.target > before.target:
            reason = "recovery"
        elif pressure == "critical":
            reason = "critical"
        else:
            reason = "pressure" if pressure == "constrained" else "waiting"
        self.changes.append(SlotChange(self.elapsed, after.target, after.issued, reason))

    def snapshot(self) -> WorkSnapshot:
        """Export immutable metrics only, never borrowed handles or launch arguments."""
        assert self.process_id is not None
        return WorkSnapshot(
            kind=self.work.kind,
            key=self.request.key,
            runner=self.request.build.runner if self.request.build else None,
            requested_parallel=self.request.parallel,
            elapsed_seconds=self.elapsed,
            slot_changes=tuple(self.changes),
            last_resize_failure=self.last_resize_failure,
            process_id=self.process_id,
            plan=self.plan,
            slots=self.pool.slots if self.pool else None,
            remaining_reservation_bytes=self.remaining,
            usage=self.usage,
            enforcement=self.group.enforcement if self.group else None,
        )

    async def prepare(self, stack: AsyncExitStack, child_env: dict[str, str]) -> ProcessGroup:
        """Create native objects only after the final child environment is known."""
        platform = self.service.platform
        if self.service.policy.mode == "observe":
            return SampleGroup()
        if self.plan.strategy == "jobserver":
            self.pool = await stack.enter_async_context(
                platform.jobserver(self.plan.initial_workers, self.plan.ceiling),
            )
            self.pool.configure(child_env)
        if self.work.kind == "build" and any(
            "--jobserver-" in child_env.get(key, "") for key in ("MAKEFLAGS", "MFLAGS")
        ):
            if not self.pool and self.plan.strategy != "unchanged":
                raise ResourceError(
                    "conflicting_flags",
                    "Build not started. Remove or explicitly allow the external jobserver.",
                )
        limits, required = self.service.controls(self.work)
        return await stack.enter_async_context(platform.prepare(limits, required))

    async def bind(self, pid: int) -> ProcessGroup | None:
        """Verify required controls before execution, degrading optional placement explicitly."""
        if not self.group:
            return None
        _, required = self.service.controls(self.work)
        try:
            birth = psutil.Process(pid).create_time()
            check_controls(await self.group.bind(pid, birth), required)
        except (ResourceError, OSError, psutil.Error):
            if required:
                raise
            outcome = ControlResult("placement", "skipped", "none", "parent_restriction")
            self.group = SampleGroup((outcome,))
            with suppress(psutil.Error):
                await self.group.bind(pid, psutil.Process(pid).create_time())
        return self.group

    def check_launch(self) -> None:
        """Revalidate the reserved growth against the most recent host sample before spawn."""
        if self.service.stopping:
            raise ResourceError("closed", "Server shutting down. No process started.")
        if self.service.policy.mode != "manage":
            return
        pressure, available = self.service.pressure(exclude=self)
        if pressure != "critical" and available is not None and self.remaining <= available:
            return
        raise LaunchDeferred(
            Deferred(
                self.service.revision,
                "stale" if available is None else "memory",
                self.remaining,
                available,
            ),
        )

    @asynccontextmanager
    async def launch(
        self,
        process_id: int,
        child_env: dict[str, str],
    ) -> AsyncGenerator[ProcessGroup | None]:
        """Transfer this booking to ProcessService exactly once, including on failure."""
        if self.claimed or self not in self.service.bookings or self.service.stopping:
            raise ResourceError("expired", "Resource permit expired. No process started.")
        self.check_launch()
        self.claimed = True
        try:
            async with AsyncExitStack() as stack:
                if self.service.policy.mode != "off":
                    try:
                        self.group = await self.prepare(stack, child_env)
                    except OSError as error:
                        raise ResourceError(
                            "native_failure",
                            "No process started. Check resource permissions and temp storage.",
                        ) from error
                self.check_launch()
                if self.admission_timer:
                    deadline = self.admission_timer.when()
                    if deadline is not None and asyncio.get_running_loop().time() >= deadline:
                        raise TimeoutError
                    self.admission_timer.reschedule(None)
                    self.admission_timer = None
                self.started = time.monotonic()
                self.process_id = process_id
                if self.pool:
                    slots = self.pool.slots
                    self.changes.append(SlotChange(0, slots.target, slots.issued, "start"))
                try:
                    yield self.group
                finally:
                    async with self.sampling:
                        if self.group:
                            with suppress(OSError, psutil.Error):
                                self.usage = await self.group.sample()
        finally:
            self.service.release(self)


def pressure_limits(host: HostSample, policy: ResourcePolicy) -> tuple[int, bool, bool]:
    """Combine the tightest physical, commit and visible ancestor constraints."""
    capacity = (host.available_bytes or 0) - policy.reserve_bytes
    critical = constrained = False
    native = host.native
    if isinstance(native, WindowsPressure):
        if native.commit_limit_bytes is not None and native.commit_used_bytes is not None:
            commit = native.commit_limit_bytes - native.commit_used_bytes
            capacity = min(capacity, commit - policy.commit_reserve_bytes)
        if isinstance(native.parent_job_headroom_bytes, int):
            capacity = min(capacity, native.parent_job_headroom_bytes)
        critical = bool(native.low_memory)
    if isinstance(native, LinuxPressure):
        for bound in (native.memory_max_headroom_bytes, native.memory_high_headroom_bytes):
            if isinstance(bound, int):
                capacity = min(capacity, bound)
        critical = bool(native.oom_kills_delta or native.memory and (native.memory.full or 0) >= .1)
        constrained = bool(native.high_events_delta or native.memory and native.memory.some >= .1)
    return max(0, capacity), critical or capacity <= 0, constrained


class ResourceService:  # pylint: disable=too-many-instance-attributes
    """Reserve shared capacity and monitor process trees without acquiring feature locks."""

    def __init__(self, policy: ResourcePolicy, platform: ResourcePlatform) -> None:
        """Validate operator policy and defer OS probes until the first lifespan."""
        validate(policy)
        self.policy = policy
        self.platform = platform
        self.rules = {item.kind: item for item in policy.work}
        self.bookings: set[Permit] = set()
        self.recent: deque[WorkSnapshot] = deque(maxlen=32)
        self.capabilities: tuple[Capability, ...] = ()
        self.host: HostSample | None = None
        self.monitor: asyncio.Task[None] | None = None
        self.revision = 0
        self.changed = asyncio.Event()
        self.stopping = False
        self.recover_at = self.trim_until = 0.0

    def controls(self, work: WorkPolicy) -> tuple[Limits | None, frozenset[Control]]:
        """Return the chosen platform's settings and required controls."""
        if self.platform.name == "windows":
            return work.windows, work.required_windows
        if self.platform.name == "linux":
            return work.linux, work.required_linux
        return None, work.required_windows | work.required_linux

    async def initialize(self) -> None:
        """Probe native capabilities once and take the first sample before startup work."""
        if self.policy.mode == "off" or self.monitor:
            return
        self.capabilities = await self.platform.probe()
        await self.refresh()
        self.monitor = asyncio.create_task(self.run())

    def publish(self) -> None:
        """Wake all waiters on the previous revision without storing a queue."""
        self.revision += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def release(self, permit: Permit) -> None:
        """Refund a booking at most once and retain bounded final accounting."""
        if permit in self.bookings:
            self.bookings.remove(permit)
            if permit.process_id is not None:
                self.recent.append(replace(permit.snapshot(), remaining_reservation_bytes=0))
            self.publish()

    def pressure(self, *, exclude: Permit | None = None) -> tuple[Pressure, int | None]:
        """Check telemetry and charge outstanding growth once, excluding a plan under review."""
        host = self.host
        if (
            not host or host.available_bytes is None
            or time.monotonic() - host.at > self.policy.stale_seconds
        ):
            return "unknown", None
        capacity, critical, constrained = pressure_limits(host, self.policy)
        reserved = sum(p.remaining for p in self.bookings if p is not exclude)
        free = max(0, capacity - reserved)
        if critical:
            return "critical", 0
        if any(item.usage and item.usage.signaled_controls for item in self.bookings):
            constrained = True
        if constrained or free < self.policy.recovery_margin_bytes:
            return "constrained", free
        return "normal", free

    def snapshot(self) -> ResourceSnapshot:
        """Return current immutable values without OS calls or waiting on the monitor."""
        pressure, free = self.pressure()
        keep = self.policy.max_clangd_sessions
        if time.monotonic() < self.trim_until or pressure in ("critical", "unknown"):
            keep = 0
        elif pressure == "constrained":
            keep = min(1, keep)
        active = sorted(
            (item.snapshot() for item in self.bookings if item.process_id is not None),
            key=lambda item: item.process_id,
        )
        return ResourceSnapshot(
            revision=self.revision,
            mode=self.policy.mode,
            platform=self.platform.name,
            capabilities=self.capabilities,
            host=self.host,
            pressure=pressure,
            headroom_bytes=free,
            reserved_bytes=sum(item.remaining for item in self.bookings),
            available_workers=max(
                0,
                self.policy.max_total_workers - sum(p.workers for p in self.bookings),
            ),
            analysis=AnalysisBudget(
                max_resident=self.policy.max_clangd_sessions,
                max_concurrent=self.policy.max_clangd_sessions if pressure == "normal" else 1,
                keep_idle=keep,
                idle_seconds=self.policy.clangd_idle_seconds,
            ),
            active=tuple(active),
            recent=tuple(self.recent),
            policy=self.policy,
        )

    def tree_capacity(self, rule: WorkPolicy) -> int | None:
        """Respect a tighter per-job or per-leaf memory policy during planning."""
        if self.platform.name == "windows" and rule.windows:
            return rule.windows.job_commit_bytes
        if self.platform.name == "linux" and rule.linux:
            return rule.linux.memory_high_bytes or rule.linux.memory_max_bytes
        return None

    def estimate(self, kind: Work) -> WorkPolicy:
        """Raise worker estimates for recent, complete peaks in the same accounting domain."""
        rule = self.rules[kind]
        if self.policy.mode != "manage" or not rule.worker_bytes:
            return rule
        basis = {"windows": "job_commit", "linux": "cgroup_charge"}.get(self.platform.name)
        cost = rule.worker_bytes
        for item in self.recent:
            usage = item.usage
            if item.kind != kind or not usage or usage.partial or usage.basis != basis:
                continue
            # A dynamic pool may have grown after launch. Charge the peak across
            # its ceiling to avoid assigning all that growth to one worker.
            width = item.plan.ceiling if item.slots else item.plan.initial_workers
            peak = (usage.peak_bytes or 0) - rule.base_bytes
            cost = max(cost, (peak + width - 1) // width)
        return replace(rule, worker_bytes=cost) if cost > rule.worker_bytes else rule

    def capacity(self, request: Request) -> int | Deferred:
        """Check feasibility without probing a build tool or charging any slots."""
        if self.stopping:
            raise ResourceError("closed", "Server shutting down. No process started.")
        if request.parallel is not None and request.parallel < 1:
            raise ResourceError("invalid_request", "Set parallel to at least 1 or omit it.")
        rule = self.estimate(request.kind)
        state = self.snapshot()
        workers = min(rule.max_workers, request.parallel or rule.max_workers)
        if self.policy.mode == "manage":
            workers = min(workers, state.available_workers)
            room = (state.headroom_bytes or 0) - rule.base_bytes
            ceiling = self.tree_capacity(rule)
            if ceiling is not None:
                if ceiling < rule.base_bytes + rule.worker_bytes:
                    raise ResourceError(
                        "invalid_policy",
                        f"Operator {rule.kind} memory limit is below the one-worker estimate. "
                        "Adjust the limit or cost estimate. No process started.",
                    )
                room = min(room, ceiling - rule.base_bytes)
            reason = "workers"
            if room < rule.worker_bytes or state.pressure in ("critical", "unknown"):
                workers = 0
                reason = "stale" if state.pressure == "unknown" else "memory"
            elif rule.worker_bytes:
                workers = min(workers, room // rule.worker_bytes)
            sessions = sum(p.work.kind == "clangd" for p in self.bookings)
            if request.kind == "clangd" and sessions >= state.analysis.max_resident:
                workers = 0
                reason = "sessions"
            if workers <= 0:
                now = time.monotonic()
                if now >= self.trim_until:
                    self.publish()
                self.trim_until = now + self.policy.recovery_seconds
                return Deferred(
                    self.revision,
                    reason,
                    rule.base_bytes + rule.worker_bytes,
                    state.headroom_bytes,
                )
        return workers

    def decide(self, request: Request) -> Permit | Deferred:
        """Recheck available workers immediately before booking a launch."""
        workers = self.capacity(request)
        if isinstance(workers, Deferred):
            return workers
        rule = self.estimate(request.kind)
        dynamic = any(
            c.control == "jobserver" and c.availability == "supported"
            for c in self.capabilities
        )
        plan = execution_plan(request, self.policy, rule, workers, dynamic)
        key = "".join(char for char in request.key[:120] if char.isprintable())
        if len(request.key) > 120:
            key += "\u2026"
        return Permit(self, rule, plan, replace(request, key=key))

    @contextmanager
    def reserve(self, request: Request) -> Generator[Permit | Deferred]:
        """Book capacity atomically, refunding unclaimed permits even on cancellation."""
        decision = self.decide(request)
        if isinstance(decision, Deferred):
            yield decision
            return
        self.bookings.add(decision)
        self.publish()
        try:
            yield decision
        finally:
            if not decision.claimed:
                self.release(decision)

    async def wait_for_change(self, after: int, *, deadline: float) -> ResourceSnapshot:
        """Avoid lost wakeups while enforcing one monotonic admission deadline."""
        try:
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError
            async with asyncio.timeout_at(deadline):
                while after >= self.revision and not self.stopping:
                    await self.changed.wait()
        except TimeoutError as error:
            raise ResourceError(
                "deadline",
                f"Resource admission timed out after {self.policy.wait_seconds:g}s. "
                "No process started. Free memory or reduce parallel.",
            ) from error
        if self.stopping:
            raise ResourceError("closed", "Server shutting down. No process started.")
        return self.snapshot()

    def request_idle_reclaim(self, process_id: int) -> bool:
        """Coalesce Linux reclaim requests for owned language-server sessions."""
        for item in self.bookings:
            if (
                item.process_id == process_id and item.work.kind == "clangd"
                and item.work.linux and item.work.linux.idle_reclaim_bytes
                and hasattr(item.group, "reclaim")
            ):
                item.reclaim = True
                return True
        return False

    async def inspect(self, item: Permit) -> None:
        """Serialize telemetry with disposal of this particular OS group."""
        async with item.sampling:
            if item not in self.bookings or not item.group:
                return
            try:
                item.usage = await item.group.sample()
                if item.reclaim and item.work.linux:
                    item.reclaim = False
                    await item.group.reclaim(item.work.linux.idle_reclaim_bytes)
            except (OSError, psutil.Error):
                item.usage = None

    async def regulate(self) -> None:
        """Shed work promptly and restore only one slot per stable recovery interval."""
        state = self.snapshot()
        now = time.monotonic()
        shrink = state.pressure in ("critical", "constrained") or now < self.trim_until
        if state.pressure != "normal" or shrink:
            self.recover_at = now + self.policy.recovery_seconds
        for item in tuple(self.bookings):
            if item.pool is None or item.process_id is None:
                continue
            target = item.pool.slots.target
            cap = self.tree_capacity(item.work)
            next_cost = item.work.base_bytes + (target + 1) * item.work.worker_bytes
            fits = (
                (cap is None or next_cost <= cap)
                and (state.headroom_bytes or 0)
                >= item.work.worker_bytes + self.policy.recovery_margin_bytes
            )
            if shrink:
                target = 1 if state.pressure == "critical" else max(1, target // 2)
            elif (
                now >= self.recover_at and state.available_workers
                and item.workers == target < item.plan.ceiling and fits
            ):
                target += 1
                self.recover_at = now + self.policy.recovery_seconds
            try:
                await item.resize(target, state.pressure)
            except (ResourceError, OSError) as error:
                native = error.__cause__ if isinstance(error, ResourceError) else error
                reason = error.reason if isinstance(error, ResourceError) else "native_failure"
                item.last_resize_failure = ResizeFailure(
                    item.elapsed,
                    target,
                    reason,
                    getattr(native, "winerror", None) or getattr(native, "errno", None),
                )
                self.recover_at = now + self.policy.recovery_seconds

    async def refresh(self) -> None:
        """Refresh sensors and publish one revision even when telemetry is unavailable."""
        try:
            self.host = await self.platform.sample()
        except (OSError, psutil.Error):
            self.host = None
        await asyncio.gather(*(self.inspect(item) for item in tuple(self.bookings)))
        if self.policy.mode == "manage":
            await self.regulate()
        self.publish()

    async def run(self) -> None:
        """Sample on the timer and earlier native pressure events."""
        while True:
            await self.platform.wait_for_pressure(time.monotonic() + self.policy.sample_seconds)
            await self.refresh()

    def stop_admission(self) -> None:
        """Reject new permits and wake pending callers before process shutdown."""
        self.stopping = True
        self.publish()

    async def close(self) -> None:
        """Stop the sampler after all managed processes have closed."""
        self.stop_admission()
        if self.monitor:
            self.monitor.cancel()
            with suppress(asyncio.CancelledError):
                await self.monitor
            self.monitor = None
        await self.platform.close()
