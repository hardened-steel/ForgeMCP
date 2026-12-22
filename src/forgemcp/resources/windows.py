"""Windows Job Object accounting, CPU policy and system commit pressure."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import ctypes as ct
from dataclasses import replace
import time

import psutil

from .errors import ResourceError
from .os_resources import (
    Capability,
    Control,
    ControlResult,
    CpuCap,
    CpuRange,
    CpuWeight,
    Enforcement,
    HostSample,
    Limits,
    ProcessGroup,
    Usage,
    WindowsLimits,
    WindowsPlacement,
    WindowsPressure,
)
from .portable import PortablePlatform, SampleGroup, capabilities, check_controls

kernel = ct.WinDLL("kernel32", use_last_error=True)
kernel.CreateJobObjectW.restype = ct.c_void_p
kernel.CreateMemoryResourceNotification.restype = ct.c_void_p
kernel.OpenProcess.restype = ct.c_void_p
DWORD = ct.c_uint32
SIZE = ct.c_size_t
QWORD = ct.c_uint64
EXTENDED = 9
NOTIFICATIONS = 12
VIOLATIONS = 13
CPU_RATE = 15
KILL_ON_CLOSE = 0x2000


class Extended(ct.Structure):  # pylint: disable=too-few-public-methods
    """Match JOBOBJECT_EXTENDED_LIMIT_INFORMATION including native alignment."""

    flags: int = 0
    _fields_ = [
        ("time_limits", QWORD * 2),
        ("flags", DWORD),
        ("working_sets", SIZE * 2),
        ("active_processes", DWORD),
        ("affinity_mask", SIZE),
        ("priority", DWORD),
        ("scheduling", DWORD),
        ("io", QWORD * 6),
        ("process_commit_bytes", SIZE),
        ("job_commit_bytes", SIZE),
        ("peak_process", SIZE),
        ("peak_job", SIZE),
    ]


def query[T](handle: ct.c_void_p, kind: int, data: T) -> T:
    """Read the exact native structure or report unavailable telemetry."""
    if not kernel.QueryInformationJobObject(handle, kind, ct.byref(data), ct.sizeof(data), None):
        raise ct.WinError(ct.get_last_error())
    return data


def apply(handle: ct.c_void_p, kind: int, data) -> bool:
    """Apply one native control and let its caller verify effective settings."""
    return bool(kernel.SetInformationJobObject(handle, kind, ct.byref(data), ct.sizeof(data)))


def control_result(key: Control, ok: bool) -> ControlResult:
    """Report each verified setting independently of other requested controls."""
    if ok:
        return ControlResult(key, "applied", "tree", None)
    return ControlResult(key, "failed", "none", "parent_restriction")


def commit(handle: ct.c_void_p) -> int | None:
    """Read JobMemory from JOBOBJECT_LIMIT_VIOLATION_INFORMATION."""
    try:
        return query(handle, VIOLATIONS, (QWORD * 10)())[7]
    except OSError:
        return None


def cpu_settings(cpu: CpuCap | CpuRange | CpuWeight) -> tuple[Control, int, int]:
    """Encode the CPU mode union without conflating weights and percentages."""
    if isinstance(cpu, CpuCap):
        return "cpu_cap", 5, cpu.rate
    if isinstance(cpu, CpuWeight):
        return "cpu_weight", 3, cpu.weight
    return "cpu_range", 17, cpu.minimum | (cpu.maximum << 16)


def thresholds(limits: WindowsLimits) -> tuple[int, ...]:
    """Encode IO and high commit notifications using the v1 limit structure."""
    read = limits.notify_read_bytes or 0
    write = limits.notify_write_bytes or 0
    memory = limits.notify_commit_bytes or 0
    flags = (0x10000 if read else 0) | (0x20000 if write else 0) | (512 if memory else 0)
    return read, write, 0, memory, 0, flags


class WindowsJob:
    """Assign the suspended process before resuming the target's first thread."""

    def __init__(self) -> None:
        """Create a private job with the normal kill-on-close cleanup guarantee."""
        self.handle = ct.c_void_p(kernel.CreateJobObjectW(None, None))
        info = Extended(flags=KILL_ON_CLOSE)
        if not self.handle.value or not apply(self.handle, EXTENDED, info):
            kernel.CloseHandle(self.handle)
            raise ResourceError("native_failure", "Windows cannot create an owned process job.")
        self.placement = WindowsPlacement((self.handle.value,))
        self.enforcement = Enforcement("before_exec", None, ())
        self.limits = WindowsLimits()

    def extended(self, limits: WindowsLimits) -> list[ControlResult]:
        """Set independent limits, preserving kill-on-close across each update."""
        outcomes = []
        for control, field, bit in (
            ("job_commit", "job_commit_bytes", 512),
            ("process_commit", "process_commit_bytes", 256),
            ("active_processes", "active_processes", 8),
            ("cpu_affinity", "affinity_mask", 16),
            ("cpu_priority", "priority", 32),
        ):
            value = getattr(limits, field)
            if value is None:
                continue
            if field == "priority":
                value = {"normal": 32, "below_normal": 16384, "idle": 64}[value]
            data = query(self.handle, EXTENDED, Extended())
            setattr(data, field, value)
            data.flags |= bit
            ok = apply(self.handle, EXTENDED, data)
            effective = query(self.handle, EXTENDED, Extended())
            outcomes.append(control_result(control, ok and getattr(effective, field) == value))
        return outcomes

    async def update(self, limits: Limits) -> Enforcement:
        """Verify CPU mode, thresholds and memory limits before launching work."""
        if not isinstance(limits, WindowsLimits):
            raise ResourceError("invalid_policy", "Windows requires WindowsLimits.")
        self.limits = limits
        results = [
            control_result("placement", True),
            control_result("tree_accounting", True),
            control_result("tree_termination", True),
            *self.extended(limits),
        ]
        if limits.cpu:
            key, flags, value = cpu_settings(limits.cpu)
            cpu = (DWORD * 2)(flags, value)
            ok = apply(self.handle, CPU_RATE, cpu)
            ok = ok and tuple(query(self.handle, CPU_RATE, cpu)) == (flags, value)
            results.append(control_result(key, ok))
        data = thresholds(limits)
        if data[-1]:
            info = (QWORD * 6)(*data)
            ok = apply(self.handle, NOTIFICATIONS, info)
            ok = ok and tuple(query(self.handle, NOTIFICATIONS, info)) == data
            if data[3]:
                results.append(control_result("commit_notification", ok))
            if data[0] or data[1]:
                results.append(control_result("io_notification", ok))
        self.enforcement = Enforcement(
            coverage="before_exec",
            effective=limits if all(r.state == "applied" for r in results) else None,
            results=tuple(results),
        )
        return self.enforcement

    async def bind(self, pid: int, started_at: float) -> Enforcement:
        """Assign a suspended child and optionally apply a root-only EcoQoS hint."""
        if psutil.Process(pid).create_time() != started_at:
            raise psutil.NoSuchProcess(pid)
        process = ct.c_void_p(kernel.OpenProcess(0x301, False, pid))
        try:
            if not kernel.AssignProcessToJobObject(self.handle, process):
                raise ResourceError(
                    "parent_restriction",
                    "Windows refused nested job assignment. Check the parent job policy.",
                )
            if self.limits.eco_qos is not None:
                hint = (DWORD * 3)(1, 1, int(self.limits.eco_qos))
                ok = kernel.SetProcessInformation(process, 4, ct.byref(hint), ct.sizeof(hint))
                outcome = replace(control_result("power_throttling", ok), scope="root_process")
                self.enforcement = self.enforcement.with_hint(outcome)
            return self.enforcement
        finally:
            kernel.CloseHandle(process)

    async def sample(self) -> Usage:
        """Read tree CPU, peak committed bytes and cumulative IO including exited children."""
        info = query(self.handle, EXTENDED, Extended())
        # BASIC_ACCOUNTING_INFORMATION occupies 48 bytes, then six IO counters.
        stats = query(self.handle, 8, (QWORD * 12)())
        current = commit(self.handle)
        signals = set()
        if info.peak_job >= (self.limits.notify_commit_bytes or 2**64):
            signals.add("commit_notification")
        if (
            stats[9] >= (self.limits.notify_read_bytes or 2**64)
            or stats[10] >= (self.limits.notify_write_bytes or 2**64)
        ):
            signals.add("io_notification")
        return Usage(
            at=time.monotonic(),
            basis="job_commit",
            current_bytes=current,
            peak_bytes=info.peak_job,
            cpu_seconds=(stats[0] + stats[1]) / 1e7,
            read_bytes=stats[9],
            write_bytes=stats[10],
            processes=stats[5] & 0xFFFFFFFF,
            tasks=None,
            throttled_seconds=None,
            oom_kills=None,
            signaled_controls=frozenset(signals),
            partial=current is None,
        )

    async def terminate(self) -> bool:
        """Stop all members even when grandchildren have been reparented."""
        return bool(kernel.TerminateJobObject(self.handle, 1))


class WindowsPlatform(PortablePlatform):
    """Use host commit and physical pressure alongside managed Job Objects."""

    name = "windows"

    def __init__(self) -> None:
        """Delay acquiring the low-memory handle until initialization."""
        self.low = ct.c_void_p()

    async def probe(self) -> tuple[Capability, ...]:
        """Identify available mechanisms. Individual jobs verify parent restrictions."""
        self.low = ct.c_void_p(kernel.CreateMemoryResourceNotification(0))
        supported = {
            "placement",
            "tree_termination",
            "tree_accounting",
            "jobserver",
            "cpu_cap",
            "cpu_weight",
            "cpu_range",
            "power_throttling",
            "cpu_affinity",
            "cpu_priority",
            "active_processes",
            "job_commit",
            "process_commit",
            "commit_notification",
            "io_notification",
        }
        if self.low.value:
            supported.add("pressure_events")
        return capabilities(supported)

    def read_host(self) -> HostSample:
        """Measure remaining commit separately from readily available physical RAM."""
        sample = super().read_host()
        data = (SIZE * 16)()
        if not kernel.K32GetPerformanceInfo(ct.byref(data), ct.sizeof(data)):
            raise ct.WinError(ct.get_last_error())
        remaining = None
        try:
            parent = ct.c_void_p()
            limits = query(parent, EXTENDED, Extended())
            used = commit(parent)
            if limits.flags & 512 and used is not None:
                remaining = max(0, limits.job_commit_bytes - used)
        except OSError:
            pass
        signal = DWORD()
        valid = self.low.value and kernel.QueryMemoryResourceNotification(
            self.low,
            ct.byref(signal),
        )
        pressure = WindowsPressure(
            commit_used_bytes=data[1] * data[10],
            commit_limit_bytes=data[2] * data[10],
            parent_job_headroom_bytes=remaining,
            low_memory=bool(signal.value) if valid else None,
        )
        return replace(sample, native=pressure)

    async def wait_for_pressure(self, deadline: float) -> None:
        """Wake early on a new low-memory condition without spinning on a level signal."""
        if self.low.value and kernel.WaitForSingleObject(self.low, 0) == 258:
            while time.monotonic() < deadline:
                await asyncio.sleep(min(0.1, deadline - time.monotonic()))
                if kernel.WaitForSingleObject(self.low, 0) != 258:
                    return
        else:
            await super().wait_for_pressure(deadline)

    @asynccontextmanager
    async def prepare(
        self,
        limits: Limits | None,
        required: frozenset[Control],
    ) -> AsyncGenerator[ProcessGroup]:
        """Retain the native handle until accounting and process cleanup finish."""
        try:
            job = WindowsJob()
        except ResourceError:
            if required:
                raise
            yield SampleGroup((control_result("placement", False),))
            return
        try:
            result = await job.update(limits or WindowsLimits())
            check_controls(result, required - {"power_throttling"})
            yield job
        finally:
            kernel.CloseHandle(job.handle)

    async def close(self) -> None:
        """Release the low-memory notification after the monitor exits."""
        if self.low.value:
            kernel.CloseHandle(self.low)
            self.low = ct.c_void_p()
