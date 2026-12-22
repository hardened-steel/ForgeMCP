"""Proposed OS boundary. Only ProcessService may create or terminate a child."""

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

Platform = Literal["windows", "linux", "portable"]
Availability = Literal["supported", "unsupported", "denied", "unavailable"]
Coverage = Literal["from_creation", "before_exec", "late_attach", "sample_only"]
Headroom = int | Literal["unlimited"] | None
Control = Literal[
    "placement",
    "tree_accounting",
    "tree_termination",
    "pressure_events",
    "cpu_cap",
    "cpu_weight",
    "cpu_range",
    "cpu_affinity",
    "cpu_priority",
    "power_throttling",
    "job_commit",
    "process_commit",
    "commit_notification",
    "active_processes",
    "memory_high",
    "memory_max",
    "swap_max",
    "memory_reclaim",
    "oom_group",
    "pids_max",
    "io_weight",
    "io_max",
    "io_notification",
    "jobserver",
]
Reason = Literal[
    "unsupported",
    "access_denied",
    "parent_restriction",
    "not_delegated",
    "unverified_runner",
    "conflicting_flags",
    "late_attachment",
    "telemetry_lost",
    "native_failure",
]

@dataclass(frozen=True)
class Capability:
    """Describe a probe result in this runtime's actual execution context."""

    control: Control
    availability: Availability
    reason: Reason | None

@dataclass(frozen=True)
class CpuCap:
    """Limit a Windows job in hundredths of one percent of its parent rate."""

    rate: int

@dataclass(frozen=True)
class CpuWeight:
    """Select the Windows relative scheduling mode with weight 1 through 9."""

    weight: int

@dataclass(frozen=True)
class CpuRange:
    """Request a Windows CPU reservation and ceiling in hundredths of a percent."""

    minimum: int
    maximum: int

@dataclass(frozen=True, kw_only=True)
class WindowsLimits:
    """Set independent Job Object controls and optional root-process power hints."""

    cpu: CpuCap | CpuWeight | CpuRange | None = ...
    affinity_mask: int | None = ...
    priority: Literal["normal", "below_normal", "idle"] | None = ...
    eco_qos: bool | None = ...
    job_commit_bytes: int | None = ...
    process_commit_bytes: int | None = ...
    notify_commit_bytes: int | None = ...
    notify_read_bytes: int | None = ...
    notify_write_bytes: int | None = ...
    active_processes: int | None = ...

@dataclass(frozen=True, kw_only=True)
class DeviceLimit:
    """Use an operator-selected block device and separate read and write limits."""

    major: int
    minor: int
    read_bytes_per_second: int | None = ...
    write_bytes_per_second: int | None = ...
    read_iops: int | None = ...
    write_iops: int | None = ...

@dataclass(frozen=True, kw_only=True)
class LinuxLimits:
    """Configure a private leaf in a delegated cgroup v2 hierarchy."""

    cpu_quota_us: int | None = ...
    cpu_period_us: int = ...
    cpu_weight: int | None = ...
    nice: int | None = ...
    cpus: frozenset[int] | None = ...
    memory_high_bytes: int | None = ...
    memory_max_bytes: int | None = ...
    idle_reclaim_bytes: int | None = ...
    swap_max_bytes: int | None = ...
    oom_group: bool | None = ...
    pids_max: int | None = ...
    io_weight: int | None = ...
    devices: tuple[DeviceLimit, ...] = ...

Limits = WindowsLimits | LinuxLimits

@dataclass(frozen=True)
class ControlResult:
    """Report one control's verified scope or the reason for a shortfall."""

    control: Control
    state: Literal["applied", "partial", "failed", "skipped"]
    scope: Literal["tree", "root_process", "host", "none"]
    reason: Reason | None

@dataclass(frozen=True)
class Enforcement:
    """Keep actual placement and read-back settings separate from operator intent."""

    coverage: Coverage
    effective: Limits | None
    results: tuple[ControlResult, ...]

@dataclass(frozen=True)
class Stalls:
    """Report the fraction of the last interval spent stalled, per PSI resource."""

    some: float
    full: float | None

@dataclass(frozen=True)
class LinuxPressure:
    """Report visible cgroup headroom and the worst observed host or group stalls."""

    memory_max_headroom_bytes: Headroom
    memory_high_headroom_bytes: Headroom
    swap_headroom_bytes: Headroom
    memory: Stalls | None
    cpu: Stalls | None
    io: Stalls | None
    high_events_delta: int | None
    oom_kills_delta: int | None

@dataclass(frozen=True)
class WindowsPressure:
    """Keep physical memory, system commit and enclosing job constraints distinct."""

    commit_used_bytes: int | None
    commit_limit_bytes: int | None
    parent_job_headroom_bytes: Headroom
    low_memory: bool | None

@dataclass(frozen=True)
class HostSample:
    """Describe the resources visible to the runtime at a monotonic timestamp."""

    at: float
    total_bytes: int
    available_bytes: int | None
    cpu_capacity_cores: float | None
    cpu_busy_fraction: float | None
    server_rss_bytes: int | None
    native: WindowsPressure | LinuxPressure | None

@dataclass(frozen=True)
class Usage:
    """Report cumulative counters and a clearly identified memory accounting basis."""

    at: float
    basis: Literal["job_commit", "cgroup_charge", "estimated_rss"]
    current_bytes: int | None
    peak_bytes: int | None
    cpu_seconds: float | None
    read_bytes: int | None
    write_bytes: int | None
    processes: int | None
    tasks: int | None
    throttled_seconds: float | None
    oom_kills: int | None
    signaled_controls: frozenset[Control]
    partial: bool

@dataclass(frozen=True)
class WindowsPlacement:
    """Borrow an ordered Job Object handle list during Windows process creation."""

    job_handles: tuple[int, ...]

@dataclass(frozen=True)
class LinuxPlacement:
    """Borrow the target cgroup descriptor for creation or a gated exec."""

    cgroup_fd: int
    mode: Literal["clone_into_cgroup", "gated_exec"]

@dataclass(frozen=True)
class AfterSpawn:
    """Permit an explicitly degraded attachment or observation after spawn."""

    mode: Literal["late_attach", "sample_only"]

Placement = WindowsPlacement | LinuxPlacement | AfterSpawn

class ProcessGroup(Protocol):
    """Own one native process tree from preparation through final accounting."""

    @property
    def placement(self) -> Placement:
        """Return the creation instructions consumed by the process module."""
        ...

    @property
    def enforcement(self) -> Enforcement:
        """Expose current verified controls, including partial application."""
        ...

    async def bind(self, pid: int, started_at: float) -> Enforcement:
        """Verify membership or attempt a permitted late attach using process identity."""
        ...

    async def sample(self) -> Usage:
        """Read a bounded aggregate without copying process transcripts."""
        ...

    async def update(self, limits: Limits) -> Enforcement:
        """Reconcile a complete desired set and read back the resulting controls."""
        ...

    async def terminate(self) -> bool:
        """Request tree cleanup for ProcessService and indicate whether it is confirmed."""
        ...

class LinuxProcessGroup(ProcessGroup, Protocol):
    """Provide optional explicit reclaim on a delegated, inactive workload."""

    async def reclaim(self, target_bytes: int) -> ControlResult:
        """Request bounded best-effort reclaim and leave accounting to the next sample."""
        ...

@dataclass(frozen=True)
class Slots:
    """Count the implicit first slot and outstanding, possibly borrowed, tokens."""

    target: int
    issued: int

class Jobserver(Protocol):
    """Manage a private pool for one compatible top-level build command."""

    def configure(self, child_env: dict[str, str]) -> None:
        """Install the private endpoint in the final child environment before spawn."""
        ...

    async def resize(self, target: int) -> Slots:
        """Publish a target and withdraw only free tokens without waiting for workers."""
        ...

    @property
    def slots(self) -> Slots:
        """Expose pending reductions while the controller reclaims returned tokens."""
        ...

class ResourcePlatform(Protocol):
    """Bind the Windows, Linux or limited portable implementation once per runtime."""

    @property
    def name(self) -> Platform:
        """Identify the selected implementation independently of its permissions."""
        ...

    async def probe(self) -> tuple[Capability, ...]:
        """Determine usable controls under current parent and delegation constraints."""
        ...

    async def sample(self) -> HostSample:
        """Read system headroom including applicable shared ancestor budgets."""
        ...

    async def wait_for_pressure(self, deadline: float) -> None:
        """Wake on a native signal or the next monotonic sampling deadline."""
        ...

    def prepare(
        self,
        limits: Limits | None,
        required: frozenset[Control],
    ) -> AbstractAsyncContextManager[ProcessGroup]:
        """Allocate one group and preflight required controls before executing work."""
        ...

    def jobserver(
        self,
        initial: int,
        ceiling: int,
    ) -> AbstractAsyncContextManager[Jobserver]:
        """Own one Windows semaphore or Linux FIFO through all descendant cleanup."""
        ...

    async def close(self) -> None:
        """Stop notification readers and release runtime-owned OS objects."""
        ...

class WindowsPlatform(ResourcePlatform):
    """Use process jobs, pressure events and named jobserver semaphores."""

    def __init__(self) -> None:
        """Defer OS calls to the runtime's initialization phase."""
        ...

class LinuxPlatform(ResourcePlatform):
    """Use cgroup v2 where delegated, PSI where available and private FIFOs."""

    def __init__(self, *, delegated_root: Path | None = ...) -> None:
        """Restrict cgroup creation to the operator's verified delegation."""
        ...

    def prepare(
        self,
        limits: Limits | None,
        required: frozenset[Control],
    ) -> AbstractAsyncContextManager[LinuxProcessGroup]:
        """Expose optional reclaim only on the Linux implementation."""
        ...
