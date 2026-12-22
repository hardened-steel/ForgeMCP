"""Linux PSI telemetry and opt-in private leaves on a delegated cgroup v2 mount."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Iterable
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
import os
from pathlib import Path
import time
from uuid import uuid4

import psutil

from .errors import ResourceError
from .os_resources import (
    Capability,
    Control,
    ControlResult,
    Enforcement,
    HostSample,
    Limits,
    LinuxLimits,
    LinuxPlacement,
    LinuxPressure,
    ProcessGroup,
    Stalls,
    Usage,
)
from .portable import PortablePlatform, SampleGroup, capabilities, check_controls

FILES: dict[Control, str] = {
    "cpu_cap": "cpu.max",
    "cpu_weight": "cpu.weight",
    "cpu_affinity": "cpuset.cpus",
    "memory_high": "memory.high",
    "memory_max": "memory.max",
    "swap_max": "memory.swap.max",
    "memory_reclaim": "memory.reclaim",
    "oom_group": "memory.oom.group",
    "pids_max": "pids.max",
    "io_weight": "io.weight",
    "io_max": "io.max",
    "tree_termination": "cgroup.kill",
}


def read(path: Path) -> str:
    """Read one bounded, optional kernel counter."""
    try:
        with path.open(encoding="utf-8") as stream:
            return stream.read(65536).strip()
    except OSError:
        return ""


def number(path: Path) -> int | None:
    """Keep unknown and unlimited values out of arithmetic."""
    value = read(path)
    return int(value) if value.isdecimal() else None


def counters(path: Path) -> dict[str, int]:
    """Parse the kernel's two-column cumulative counter files."""
    result = {}
    for line in read(path).splitlines():
        key, _, value = line.partition(" ")
        if value.isdecimal():
            result[key] = int(value)
    return result


def hierarchy(root: Path | None) -> tuple[Path, ...]:
    """Find visible ancestors for the runtime and optional delegated subtree."""
    relative = next(
        (
            line[3:] for line in read(Path("/proc/self/cgroup")).splitlines()
            if line.startswith("0::")
        ),
        "/",
    )
    paths = {}
    for line in read(Path("/proc/self/mountinfo")).splitlines():
        if " - cgroup2 " not in line:
            continue
        base, mount = (Path(s.replace(r"\040", " ")) for s in line.split()[3:5])
        suffix = Path(relative).relative_to(base) if Path(relative).is_relative_to(base) else Path()
        leaf = mount / suffix
        for start in (leaf, root):
            if start and ".." not in start.parts and start.is_relative_to(mount):
                for node in (start, *start.parents):
                    paths[node] = None
                    if node == mount:
                        break
    return tuple(paths)


def room(paths: Iterable[Path], limit: str, current: str) -> int | str | None:
    """Subtract each ancestor's own charge before choosing the tightest bound."""
    values = []
    unlimited = False
    for path in paths:
        maximum = read(path / limit)
        unlimited |= maximum == "max"
        if maximum.isdecimal():
            used = number(path / current)
            if used is not None:
                values.append(max(0, int(maximum) - used))
    return min(values) if values else "unlimited" if unlimited else None


def settings(limits: LinuxLimits) -> dict[Control, list[str]]:
    """Encode requested controller writes without changing any ancestor settings."""
    values = {
        "cpu_weight": limits.cpu_weight,
        "memory_high": limits.memory_high_bytes,
        "memory_max": limits.memory_max_bytes,
        "swap_max": limits.swap_max_bytes,
        "oom_group": limits.oom_group,
        "pids_max": limits.pids_max,
        "io_weight": limits.io_weight,
    }
    result = {key: [str(int(value))] for key, value in values.items() if value is not None}
    if limits.cpu_quota_us:
        result["cpu_cap"] = [f"{limits.cpu_quota_us} {limits.cpu_period_us}"]
    if limits.cpus:
        result["cpu_affinity"] = [",".join(map(str, sorted(limits.cpus)))]
    for device in limits.devices:
        line = f"{device.major}:{device.minor}"
        for name, value in (
            ("rbps", device.read_bytes_per_second),
            ("wbps", device.write_bytes_per_second),
            ("riops", device.read_iops),
            ("wiops", device.write_iops),
        ):
            if value is not None:
                line += f" {name}={value}"
        result.setdefault("io_max", []).append(line)
    return result


def matches_cpus(value: str, cpus: set[int]) -> bool:
    """Compare the kernel's normalized CPU ranges without expanding unbounded lists."""
    if not value:
        return False
    count = 0
    for part in value.split(","):
        low, _, high = part.partition("-")
        if not low.isdecimal() or not (high or low).isdecimal():
            return False
        first, last = int(low), int(high or low)
        width = last - first + 1
        if width <= 0 or count + width > len(cpus):
            return False
        if any(cpu not in cpus for cpu in range(first, last + 1)):
            return False
        count += width
    return count == len(cpus)


def apply_setting(path: Path, control: Control, lines: list[str]) -> ControlResult:
    """Verify kernel readback and distinguish normalized or rejected settings."""
    try:
        target = path / FILES[control]
        for line in lines:
            target.write_text(line, encoding="ascii")
        actual = read(target).splitlines()
        if control == "cpu_affinity":
            requested = set(map(int, lines[0].split(",")))
            verified = matches_cpus(read(path / "cpuset.cpus.effective"), requested)
        else:
            verified = all(
                any(set(line.split()) <= set(value.split()) for value in actual)
                for line in lines
            )
        if not verified:
            return ControlResult(control, "partial", "tree", "native_failure")
        return ControlResult(control, "applied", "tree", None)
    except OSError:
        return ControlResult(control, "failed", "none", "access_denied")


class Cgroup:
    """Manage a private leaf whose descriptor remains open through process exit."""

    def __init__(self, path: Path) -> None:
        """Hold an unguessable leaf under an operator-controlled parent."""
        self.path = path
        # Linux-only flags are absent from the Windows os module.
        flags = os.O_DIRECTORY | os.O_NOFOLLOW  # pylint: disable=no-member
        self.placement = LinuxPlacement(os.open(path, flags), "gated_exec")
        self.enforcement = Enforcement("before_exec", None, ())
        self.limits = LinuxLimits()

    async def update(self, limits: Limits) -> Enforcement:
        """Apply and verify requested settings before releasing the process gate."""
        if not isinstance(limits, LinuxLimits):
            raise ResourceError("invalid_policy", "Linux requires LinuxLimits.")
        results = [ControlResult("placement", "applied", "tree", None)]
        for control in ("tree_termination", "memory_reclaim"):
            if os.access(self.path / FILES[control], os.W_OK):
                results.append(ControlResult(control, "applied", "tree", None))
        if (self.path / "memory.current").exists():
            results.append(ControlResult("tree_accounting", "applied", "tree", None))
        for key, lines in settings(limits).items():
            results.append(apply_setting(self.path, key, lines))
        self.limits = limits
        verified = limits if all(r.state == "applied" for r in results) else None
        self.enforcement = Enforcement("before_exec", verified, tuple(results))
        return self.enforcement

    async def bind(self, pid: int, started_at: float) -> Enforcement:
        """Verify membership while the trusted launcher is blocked on its pipe."""
        if psutil.Process(pid).create_time() != started_at:
            raise psutil.NoSuchProcess(pid)
        members = self.path / "cgroup.procs"
        members.write_text(str(pid), encoding="ascii")
        if str(pid) not in read(members).split():
            raise ResourceError("native_failure", "Could not verify process cgroup placement.")
        if self.limits.nice is not None:
            try:
                # Linux-only calls are absent from the Windows os module.
                # pylint: disable=no-member
                os.setpriority(os.PRIO_PROCESS, pid, self.limits.nice)
                ok = os.getpriority(os.PRIO_PROCESS, pid) == self.limits.nice
            except OSError:
                ok = False
            outcome = ControlResult(
                "cpu_priority",
                "applied" if ok else "failed",
                "root_process",
                None if ok else "access_denied",
            )
            self.enforcement = self.enforcement.with_hint(outcome)
        return self.enforcement

    def usage(self) -> Usage:
        """Collect tree counters including exits and per-device cumulative traffic."""
        cpu = counters(self.path / "cpu.stat")
        events = counters(self.path / "memory.events")
        io = read(self.path / "io.stat")
        traffic = {"rbytes": 0, "wbytes": 0}
        for token in io.split():
            key, _, value = token.partition("=")
            if key in traffic and value.isdecimal():
                traffic[key] += int(value)
        memory = number(self.path / "memory.current")
        return Usage(
            at=time.monotonic(),
            basis="cgroup_charge",
            current_bytes=memory,
            peak_bytes=number(self.path / "memory.peak"),
            cpu_seconds=cpu["usage_usec"] / 1e6 if "usage_usec" in cpu else None,
            read_bytes=traffic["rbytes"] if io else None,
            write_bytes=traffic["wbytes"] if io else None,
            processes=len(read(self.path / "cgroup.procs").split()),
            tasks=number(self.path / "pids.current"),
            throttled_seconds=cpu.get("throttled_usec", 0) / 1e6,
            oom_kills=events.get("oom_kill"),
            signaled_controls=frozenset({"memory_high"} if events.get("high") else ()),
            partial=memory is None,
        )

    async def sample(self) -> Usage:
        """Read kernel files outside the event loop."""
        return await asyncio.to_thread(self.usage)

    async def reclaim(self, target_bytes: int) -> ControlResult:
        """Request one best-effort reclaim for an idle language server."""
        try:
            await asyncio.to_thread((self.path / "memory.reclaim").write_text, str(target_bytes))
        except OSError:
            return ControlResult("memory_reclaim", "failed", "none", "native_failure")
        return ControlResult("memory_reclaim", "applied", "tree", None)

    async def terminate(self) -> bool:
        """Target only this private subtree and verify that it drained."""
        if counters(self.path / "cgroup.events").get("populated") == 0:
            return True
        with suppress(OSError):
            (self.path / "cgroup.kill").write_text("1", encoding="ascii")
        return counters(self.path / "cgroup.events").get("populated") == 0


class LinuxPlatform(PortablePlatform):
    """Combine visible cgroup headroom with host and per-group pressure signals."""

    name = "linux"

    def __init__(self, *, delegated_root: Path | None = None) -> None:
        """Enable writes only for an explicitly delegated cgroup v2 directory."""
        self.root = delegated_root.resolve() if delegated_root else None
        self.paths = hierarchy(self.root)
        if self.root and (
            self.root not in self.paths or not (self.root / "cgroup.controllers").exists()
        ):
            raise ResourceError("not_delegated", "Select an existing delegated cgroup v2 root.")
        self.previous: dict[tuple[Path, str], int] = {}
        self.last = time.monotonic()

    async def probe(self) -> tuple[Capability, ...]:
        """Report pressure and delegated control availability independently."""
        supported = {"jobserver"}
        if Path("/proc/pressure/memory").exists():
            supported.add("pressure_events")
        if self.root and os.access(self.root, os.W_OK):
            supported.update(("placement", "tree_accounting", "cpu_priority"))
            supported.update(key for key, name in FILES.items() if (self.root / name).exists())
        return capabilities(supported)

    def delta(self, path: Path, key: str, value: int) -> int:
        """Compute nonnegative sample deltas, tolerating reset counters."""
        last = self.previous.get((path, key), value)
        self.previous[path, key] = value
        return max(0, value - last)

    def stalls(self, resource: str, elapsed: float) -> Stalls | None:
        """Compare total microseconds stalled across PSI files for this interval."""
        paths = [Path("/proc/pressure") / resource]
        paths.extend(node / f"{resource}.pressure" for node in self.paths)
        values = {}
        for path in paths:
            for line in read(path).splitlines():
                key = line.split()[0]
                value = line.partition("total=")[2]
                if value.isdecimal():
                    fraction = self.delta(path, key, int(value)) / elapsed
                    values[key] = min(1.0, max(values.get(key, 0), fraction))
        return Stalls(values["some"], values.get("full")) if "some" in values else None

    def read_host(self) -> HostSample:
        """Apply CPU quotas and track cgroup memory events as early warnings."""
        host = super().read_host()
        elapsed = max(1, (host.at - self.last) * 1e6)
        self.last = host.at
        capacity = host.cpu_capacity_cores
        events = {}
        for node in self.paths:
            quota, _, period = read(node / "cpu.max").partition(" ")
            if quota.isdecimal() and period.isdecimal() and int(period):
                capacity = min(capacity or float("inf"), int(quota) / int(period))
            for key, value in counters(node / "memory.events").items():
                events[key] = max(events.get(key, 0), self.delta(node, key, value))
        pressure = LinuxPressure(
            memory_max_headroom_bytes=room(self.paths, "memory.max", "memory.current"),
            memory_high_headroom_bytes=room(self.paths, "memory.high", "memory.current"),
            swap_headroom_bytes=room(self.paths, "memory.swap.max", "memory.swap.current"),
            memory=self.stalls("memory", elapsed),
            cpu=self.stalls("cpu", elapsed),
            io=self.stalls("io", elapsed),
            high_events_delta=events.get("high"),
            oom_kills_delta=events.get("oom_kill"),
        )
        return replace(host, cpu_capacity_cores=capacity, native=pressure)

    @asynccontextmanager
    async def prepare(
        self,
        limits: Limits | None,
        required: frozenset[Control],
    ) -> AsyncGenerator[ProcessGroup]:
        """Never enable controllers, change ancestors or remove a foreign group."""
        path = self.root / ("forgemcp-" + uuid4().hex) if self.root else None
        if path:
            try:
                path.mkdir()
            except OSError:
                path = None
        if path is None:
            skipped = tuple(
                ControlResult(key, "skipped", "none", "not_delegated")
                for key in settings(limits or LinuxLimits())
            )
            group = SampleGroup(skipped)
            check_controls(group.enforcement, required)
            yield group
            return
        try:
            leaf = Cgroup(path)
            try:
                check_controls(
                    await leaf.update(limits or LinuxLimits()),
                    required - {"cpu_priority"},
                )
                yield leaf
            finally:
                os.close(leaf.placement.cgroup_fd)
        finally:
            for _ in range(10):
                try:
                    path.rmdir()
                    break
                except OSError:
                    await asyncio.sleep(.01)
