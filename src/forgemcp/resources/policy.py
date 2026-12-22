"""Operator defaults, policy validation and worker selection."""

from dataclasses import fields
import math
from typing import get_args

from .errors import ResourceError
from .models import ExecutionPlan, Mode, Request, ResourcePolicy, Work, WorkPolicy
from .os_resources import CpuCap, CpuRange, CpuWeight, LinuxLimits, WindowsLimits

GIB = 1024**3


def default_policy(mode: Mode = "off") -> ResourcePolicy:
    """Supply conservative estimates for a development workstation, in bytes."""
    return ResourcePolicy(
        mode=mode,
        reserve_bytes=2 * GIB,
        commit_reserve_bytes=2 * GIB,
        recovery_margin_bytes=GIB,
        sample_seconds=0.5,
        stale_seconds=5,
        recovery_seconds=3,
        wait_seconds=30,
        max_total_workers=8,
        max_clangd_sessions=2,
        clangd_idle_seconds=300,
        work=(
            WorkPolicy(kind="configure", base_bytes=GIB, worker_bytes=0, max_workers=1),
            WorkPolicy(kind="build", base_bytes=GIB, worker_bytes=3 * GIB // 2, max_workers=8),
            WorkPolicy(kind="ctest", base_bytes=GIB, worker_bytes=GIB, max_workers=4),
            WorkPolicy(kind="run_test", base_bytes=GIB, worker_bytes=0, max_workers=1),
            WorkPolicy(kind="clangd", base_bytes=GIB, worker_bytes=GIB // 2, max_workers=2),
        ),
    )


def require(valid: bool, rule: str) -> None:
    """Reject invalid operator settings before starting the monitor."""
    if not valid:
        raise ResourceError("invalid_policy", f"Correct the operator resource policy. {rule}")


def validate_windows(limits: WindowsLimits) -> None:
    """Validate mutually exclusive rate modes and native integer ranges."""
    match limits.cpu:
        case CpuCap(rate):
            require(1 <= rate <= 10000, "cpu.rate must be 1..10000.")
        case CpuWeight(weight):
            require(1 <= weight <= 9, "cpu.weight must be 1..9.")
        case CpuRange(low, high):
            require(0 <= low <= high and 1 <= high <= 10000, "Invalid CPU minimum/maximum.")
    for item in fields(limits):
        value = getattr(limits, item.name)
        if isinstance(value, int) and not isinstance(value, bool):
            bits = 32 if item.name == "active_processes" else 64
            require(0 < value < 2**bits, f"{item.name} must be a positive {bits}-bit integer.")


def validate_linux(limits: LinuxLimits) -> None:
    """Check cgroup limits before touching a delegated directory."""
    high, maximum = limits.memory_high_bytes, limits.memory_max_bytes
    if high is not None and maximum is not None:
        require(high <= maximum, "memory_high_bytes exceeds memory_max_bytes.")
    require(1000 <= limits.cpu_period_us <= 1000000, "cpu_period_us must be 1000..1000000.")
    if limits.cpu_quota_us is not None:
        require(limits.cpu_quota_us >= 1000, "cpu_quota_us must be at least 1000.")
    for weight in (limits.cpu_weight, limits.io_weight):
        require(weight is None or 1 <= weight <= 10000, "Weights must be 1..10000.")
    require(limits.nice is None or 0 <= limits.nice <= 19, "nice must be 0..19.")
    if limits.cpus is not None:
        require(bool(limits.cpus) and min(limits.cpus) >= 0, "Supply valid cpus.")
    for item in fields(limits):
        value = getattr(limits, item.name)
        if value is not None and (item.name.endswith("_bytes") or item.name == "pids_max"):
            require(value >= int(item.name != "swap_max_bytes"), f"Invalid {item.name}.")
    for device in limits.devices:
        rates = [getattr(device, f.name) for f in fields(device)[2:]]
        require(min(device.major, device.minor) >= 0, "Device numbers must be nonnegative.")
        require(
            any(rates) and all(rate is None or rate > 0 for rate in rates),
            "Set at least one positive I/O rate per device.",
        )


def validate(policy: ResourcePolicy) -> None:
    """Require one bounded policy for each kind of managed launch."""
    require(policy.mode in get_args(Mode), "Select off, observe or manage.")
    require(
        sorted(w.kind for w in policy.work) == sorted(get_args(Work)),
        "Define configure, build, ctest, run_test and clangd exactly once in work.",
    )
    for item in fields(policy):
        value = getattr(policy, item.name)
        if item.name.endswith("_seconds"):
            require(math.isfinite(value) and value > 0, f"{item.name} must be finite and positive.")
        if item.name.endswith("_bytes"):
            require(value >= 0, f"{item.name} must be nonnegative.")
    require(policy.stale_seconds > policy.sample_seconds, "Increase stale_seconds.")
    require(1 <= policy.max_total_workers <= 1024, "max_total_workers must be 1..1024.")
    require(policy.max_clangd_sessions >= 1, "max_clangd_sessions must be positive.")
    for work in policy.work:
        require(min(work.base_bytes, work.worker_bytes) >= 0, "Use nonnegative cost estimates.")
        require(1 <= work.max_workers <= 1024, "max_workers must be 1..1024.")
        if work.require_worker_bound:
            require(
                work.kind in ("ctest", "build", "clangd"),
                "configure and run_test cannot guarantee a worker bound.",
            )
        if work.windows:
            validate_windows(work.windows)
        if work.linux:
            validate_linux(work.linux)
        if work.required_windows or work.required_linux or work.require_worker_bound:
            require(policy.mode == "manage", "Required controls need mode=manage.")
        require(
            not work.require_from_creation,
            "This launcher supports before-exec placement only. Disable require_from_creation.",
        )


def execution_plan(
    request: Request,
    policy: ResourcePolicy,
    work: WorkPolicy,
    workers: int,
    dynamic: bool,
) -> ExecutionPlan:
    """Choose cooperative scheduling only for a verified native tool and environment."""
    ceiling = min(work.max_workers, policy.max_total_workers, request.parallel or 1024)
    if policy.mode != "manage":
        return ExecutionPlan("unchanged", request.parallel or 1, ceiling, None)
    if request.kind in ("ctest", "clangd"):
        strategy = "clangd" if request.kind == "clangd" else "fixed"
        return ExecutionPlan(strategy, workers, ceiling, None)
    if request.kind != "build":
        return ExecutionPlan("single", 1, 1, None)
    build = request.build
    if build and build.external_jobserver:
        if not policy.allow_external_jobserver or work.require_worker_bound or request.parallel:
            raise ResourceError(
                "conflicting_flags",
                "Build did not start. Remove the external MAKEFLAGS jobserver or omit "
                "parallel and have the operator enable allow_external_jobserver.",
            )
        return ExecutionPlan("unchanged", workers, ceiling, "conflicting_flags")
    if build and build.jobserver_compatible and not build.conflict and dynamic:
        minimum = {"ninja": (1, 13), "gnu_make": (4, 4)}.get(build.runner)
        if minimum and (build.version or ()) >= minimum:
            return ExecutionPlan("jobserver", workers, ceiling, None)
    if work.require_worker_bound and (not build or build.runner not in ("gnu_make", "ninja")):
        raise ResourceError(
            "unverified_runner",
            "Build did not start. Select a profile with a known Ninja or GNU Make runner.",
        )
    return ExecutionPlan("fixed", workers, ceiling, build and build.conflict or "unverified_runner")
