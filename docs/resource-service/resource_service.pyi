"""Proposed in-process API for CMake, clangd, ProcessService and runtime monitoring."""

from contextlib import AbstractAsyncContextManager, AbstractContextManager
from dataclasses import dataclass
from typing import Literal

from os_resources import (
    Capability,
    Control,
    Enforcement,
    HostSample,
    LinuxLimits,
    Platform,
    ProcessGroup,
    Reason,
    ResourcePlatform,
    Slots,
    Usage,
    WindowsLimits,
)

Work = Literal["configure", "build", "ctest", "run_test", "clangd"]
Pressure = Literal["normal", "constrained", "critical", "unknown"]
Runner = Literal["ninja", "gnu_make", "msbuild", "other", "unknown"]
Mode = Literal["off", "observe", "manage"]

@dataclass(frozen=True, kw_only=True)
class WorkPolicy:
    """Supply operator estimates per process tree and incremental worker."""

    kind: Work
    base_bytes: int
    worker_bytes: int
    max_workers: int
    require_worker_bound: bool = ...
    require_from_creation: bool = ...
    windows: WindowsLimits | None = ...
    linux: LinuxLimits | None = ...
    required_windows: frozenset[Control] = ...
    required_linux: frozenset[Control] = ...

@dataclass(frozen=True, kw_only=True)
class ResourcePolicy:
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
    allow_external_jobserver: bool = ...

@dataclass(frozen=True, kw_only=True)
class BuildRunner:
    """Describe the actual CMake backend and any competing parallelism controls."""

    runner: Runner
    version: tuple[int, ...] | None
    jobserver_compatible: bool
    conflict: Reason | None

@dataclass(frozen=True, kw_only=True)
class Request:
    """Request resources for one command or one long-lived clangd process."""

    kind: Work
    key: str
    parallel: int | None = ...
    build: BuildRunner | None = ...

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

class ResourceError(Exception):
    """Report a policy or native-control failure without leaking native launch data."""

    reason: Reason | Literal["invalid_policy", "expired", "closed", "deadline"]
    control: Control | None
    process_id: int | None

class Permit:
    """Reserve once and transfer responsibility for release to one process session."""

    @property
    def plan(self) -> ExecutionPlan:
        """Expose launch settings to the typed tool method before argv construction."""
        ...

    def launch(
        self,
        process_id: int,
        child_env: dict[str, str],
    ) -> AbstractAsyncContextManager[ProcessGroup | None]:
        """Let ProcessService claim this permit and own cleanup across cancellation."""
        ...

@dataclass(frozen=True)
class AnalysisBudget:
    """Let clangd retain session ownership and pin active documents locally."""

    max_resident: int
    max_concurrent: int
    keep_idle: int
    idle_seconds: float

@dataclass(frozen=True)
class WorkSnapshot:
    """Expose one bounded attempt identified by its ForgeMCP process ID."""

    kind: Work
    process_id: int
    plan: ExecutionPlan
    slots: Slots | None
    remaining_reservation_bytes: int
    usage: Usage | None
    enforcement: Enforcement | None

@dataclass(frozen=True)
class ResourceSnapshot:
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

class ResourceService:
    """Share one budget across managed builds, tests and language servers."""

    def __init__(
        self,
        policy: ResourcePolicy,
        platform: ResourcePlatform,
    ) -> None:
        """Accept operator policy and the concrete OS adapter chosen in server.py."""
        ...

    async def initialize(self) -> None:
        """Probe features, take the initial sample and start the single monitor."""
        ...

    def snapshot(self) -> ResourceSnapshot:
        """Return the last published revision without OS calls or service locks."""
        ...

    def reserve(
        self,
        request: Request,
    ) -> AbstractContextManager[Permit | Deferred]:
        """Decide immediately and release any unclaimed reservation on scope exit."""
        ...

    def request_idle_reclaim(self, process_id: int) -> bool:
        """Queue an optional reclaim hint for an owned idle clangd process."""
        ...

    async def wait_for_change(
        self,
        after: int,
        *,
        deadline: float,
    ) -> ResourceSnapshot:
        """Wait outside feature locks for a newer revision or a monotonic deadline."""
        ...

    def stop_admission(self) -> None:
        """Reject new permits and wake pending callers before process shutdown."""
        ...

    async def close(self) -> None:
        """Finish monitoring and close native state after all sessions have drained."""
        ...
