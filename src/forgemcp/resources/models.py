"""Immutable policy and snapshots for CMake, clangd, ProcessService and runtime monitoring."""

from dataclasses import dataclass
from typing import Literal

from .os_resources import (
    Capability,
    Control,
    Enforcement,
    HostSample,
    LinuxLimits,
    Platform,
    Reason,
    Slots,
    Usage,
    WindowsLimits,
)

Work = Literal["configure", "build", "ctest", "run_test", "clangd"]
Pressure = Literal["normal", "constrained", "critical", "unknown"]
Runner = Literal["ninja", "gnu_make", "msbuild", "other", "unknown"]
Mode = Literal["off", "observe", "manage"]


@dataclass(frozen=True, kw_only=True)
class WorkPolicy:  # pylint: disable=too-many-instance-attributes
    """Supply operator estimates per process tree and incremental worker."""

    kind: Work
    base_bytes: int
    worker_bytes: int
    max_workers: int
    require_worker_bound: bool = False
    require_from_creation: bool = False
    windows: WindowsLimits | None = None
    linux: LinuxLimits | None = None
    required_windows: frozenset[Control] = frozenset()
    required_linux: frozenset[Control] = frozenset()


@dataclass(frozen=True, kw_only=True)
class ResourcePolicy:  # pylint: disable=too-many-instance-attributes
    """Set one runtime's admission, sampling and recovery thresholds."""

    mode: Mode
    reserve_bytes: int
    commit_reserve_bytes: int
    recovery_margin_bytes: int
    sample_seconds: float
    stale_seconds: float
    recovery_seconds: float
    wait_seconds: float
    max_total_workers: int
    max_clangd_sessions: int
    clangd_idle_seconds: float
    work: tuple[WorkPolicy, ...]
    allow_external_jobserver: bool = False


@dataclass(frozen=True, kw_only=True)
class BuildRunner:
    """Describe the actual CMake backend and any competing parallelism controls."""

    runner: Runner
    version: tuple[int, ...] | None
    jobserver_compatible: bool
    conflict: Reason | None
    external_jobserver: bool = False


@dataclass(frozen=True, kw_only=True)
class Request:
    """Request resources for one command or one long-lived clangd process."""

    kind: Work
    key: str
    parallel: int | None = None
    build: BuildRunner | None = None


@dataclass(frozen=True)
class ExecutionPlan:
    """Select one worker mechanism and preserve the operator and caller ceilings."""

    strategy: Literal["unchanged", "fixed", "jobserver", "clangd", "single"]
    initial_workers: int
    ceiling: int
    reason: Reason | None


@dataclass(frozen=True)
class Deferred:
    """Describe a transient refusal before any child or native group exists."""

    revision: int
    reason: Literal["memory", "commit", "pressure", "workers", "sessions", "stale"]
    required_bytes: int
    headroom_bytes: int | None


@dataclass(frozen=True)
class AnalysisBudget:
    """Let clangd retain session ownership and pin active documents locally."""

    max_resident: int
    max_concurrent: int
    keep_idle: int
    idle_seconds: float


@dataclass(frozen=True)
class SlotChange:
    """Describe a jobserver transition relative to the start of this build."""

    elapsed_seconds: float
    target: int
    issued: int
    reason: Literal["start", "pressure", "critical", "waiting", "recovery", "returned"]


@dataclass(frozen=True)
class ResizeFailure:
    """Keep the last failed jobserver request separate from confirmed slot changes."""

    elapsed_seconds: float
    target: int
    reason: str
    native_code: int | None


@dataclass(frozen=True)
class WorkSnapshot:  # pylint: disable=too-many-instance-attributes
    """Expose one bounded attempt identified by its ForgeMCP process ID."""

    kind: Work
    process_id: int
    plan: ExecutionPlan
    slots: Slots | None
    remaining_reservation_bytes: int
    usage: Usage | None
    enforcement: Enforcement | None
    key: str = ""
    runner: Runner | None = None
    requested_parallel: int | None = None
    elapsed_seconds: float = 0
    slot_changes: tuple[SlotChange, ...] = ()
    last_resize_failure: ResizeFailure | None = None


@dataclass(frozen=True)
class ResourceSnapshot:  # pylint: disable=too-many-instance-attributes
    """Publish a coherent, immutable monitor view with no environment or handles."""

    revision: int
    mode: Mode
    platform: Platform
    capabilities: tuple[Capability, ...]
    host: HostSample | None
    pressure: Pressure
    headroom_bytes: int | None
    reserved_bytes: int
    available_workers: int
    analysis: AnalysisBudget
    active: tuple[WorkSnapshot, ...]
    recent: tuple[WorkSnapshot, ...]
    policy: ResourcePolicy
