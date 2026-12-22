"""Shared admission telemetry and fallback for hosts without delegated controls."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
import os
import time
from typing import get_args

import psutil

from .errors import ResourceError
from .jobserver import open_pool
from .os_resources import (
    AfterSpawn,
    Capability,
    Control,
    ControlResult,
    Enforcement,
    HostSample,
    Jobserver,
    Limits,
    Platform,
    ProcessGroup,
    Usage,
)


def check_controls(enforcement: Enforcement, required: frozenset[Control]) -> None:
    """Fail closed if any mandatory setting could not be verified."""
    applied = {item.control for item in enforcement.results if item.state == "applied"}
    for missing in sorted(required - applied):
        raise ResourceError(
            "unsupported",
            f"Cannot enforce required {missing}. Check operator limits and OS delegation.",
            control=missing,
        )


def capabilities(supported: set[Control]) -> tuple[Capability, ...]:
    """Describe every known control, including missing permissions or OS support."""
    return tuple(
        Capability(key, "supported", None)
        if key in supported else Capability(key, "unsupported", "unsupported")
        for key in get_args(Control)
    )


class SampleGroup:
    """Track a root and a bounded number of descendants without claiming containment."""

    placement = AfterSpawn("sample_only")

    def __init__(self, results: tuple[ControlResult, ...] = ()) -> None:
        """Keep PID identity and observed peaks private to this process tree."""
        self.enforcement = Enforcement("sample_only", None, results)
        self.root: psutil.Process | None = None
        self.peak = 0

    async def bind(self, pid: int, started_at: float) -> Enforcement:
        """Verify the birth time before retaining a reference to a live PID."""
        process = psutil.Process(pid)
        if process.create_time() != started_at:
            raise psutil.NoSuchProcess(pid)
        self.root = process
        return self.enforcement

    def observe(self) -> Usage:
        """Estimate live RSS without opening unrelated command lines or environments."""
        total = count = 0
        if self.root and self.root.is_running():
            for child in [self.root, *self.root.children(recursive=True)[:255]]:
                try:
                    total += child.memory_info().rss
                    count += 1
                except psutil.Error:
                    continue
        self.peak = max(total, self.peak)
        return Usage(
            at=time.monotonic(),
            basis="estimated_rss",
            current_bytes=total if count else None,
            peak_bytes=self.peak or None,
            cpu_seconds=None,
            read_bytes=None,
            write_bytes=None,
            processes=count,
            tasks=None,
            throttled_seconds=None,
            oom_kills=None,
            signaled_controls=frozenset(),
            partial=True,
        )

    async def sample(self) -> Usage:
        """Move system process enumeration off the server event loop."""
        return await asyncio.to_thread(self.observe)

    async def update(self, limits: Limits) -> Enforcement:
        """Reject settings that would require native tree ownership."""
        raise ResourceError("unsupported", "Only process sampling is available on this host.")

    async def terminate(self) -> bool:
        """Leave cleanup to the existing ProcessService fallback."""
        return False


class PortablePlatform:
    """Read portable telemetry without creating native policy objects."""

    name: Platform = "portable"

    async def probe(self) -> tuple[Capability, ...]:
        """Advertise no native guarantees in portable mode."""
        return capabilities(set())

    def read_host(self) -> HostSample:
        """Collect physical headroom and effective CPU count in one worker."""
        memory = psutil.virtual_memory()
        return HostSample(
            at=time.monotonic(),
            total_bytes=memory.total,
            available_bytes=memory.available,
            cpu_capacity_cores=os.process_cpu_count(),
            cpu_busy_fraction=psutil.cpu_percent() / 100,
            server_rss_bytes=psutil.Process().memory_info().rss,
            native=None,
        )

    async def sample(self) -> HostSample:
        """Avoid blocking protocol work during host telemetry reads."""
        return await asyncio.to_thread(self.read_host)

    async def wait_for_pressure(self, deadline: float) -> None:
        """Fall back to the next sample timer."""
        await asyncio.sleep(max(0, deadline - time.monotonic()))

    @asynccontextmanager
    async def prepare(
        self,
        limits: Limits | None,
        required: frozenset[Control],
    ) -> AsyncGenerator[ProcessGroup]:
        """Reject mandatory controls instead of claiming sampling can enforce them."""
        del limits
        group = SampleGroup()
        check_controls(group.enforcement, required)
        yield group

    def jobserver(
        self,
        initial: int,
        ceiling: int,
    ) -> AbstractAsyncContextManager[Jobserver]:
        """Use fixed scheduling on platforms without a token transport."""
        if self.name == "portable":
            raise ResourceError("unsupported", "Use a fixed parallel count on this platform.")
        return open_pool(self.name, initial, ceiling)

    async def close(self) -> None:
        """No system handles survive portable sampling."""
