"""Choose a verified CMake worker mechanism and coordinate the mutation lock."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from dataclasses import replace
import os
from pathlib import Path
import re
from typing import TYPE_CHECKING

from forgemcp.process.errors import ProcessError
from forgemcp.resources.errors import ResourceError
from forgemcp.resources.models import BuildRunner, Deferred, Request
from forgemcp.resources.service import Permit
from forgemcp.toolchain.errors import ToolchainError

from .models import CMakeProfile

if TYPE_CHECKING:
    from .service import CMakeService


async def build_runner(
    service: CMakeService,
    profile: CMakeProfile | None,
    key: str,
    versions: dict[Path, str],
) -> BuildRunner:
    """Trust only a registered runner matching the validated build tree."""
    toolset = service.toolset(key)
    env = os.environ.copy() if toolset.inherit_environment else {}
    env.update(toolset.environment or {})
    conflict = None
    if any(env.get(k) for k in ("MAKEFLAGS", "MFLAGS", "CMAKE_BUILD_PARALLEL_LEVEL")):
        conflict = "conflicting_flags"
    external = any("--jobserver-" in env.get(k, "") for k in ("MAKEFLAGS", "MFLAGS"))
    cache = service.require_configured(profile) if profile else {}
    generator = cache.get("CMAKE_GENERATOR", "")
    name = {
        "Ninja": "ninja",
        "Ninja Multi-Config": "ninja",
        "Unix Makefiles": "make",
        "MinGW Makefiles": "make",
    }.get(generator)
    unknown = BuildRunner(
        runner="msbuild" if generator.startswith("Visual Studio ") else "unknown",
        version=None,
        jobserver_compatible=False,
        conflict=conflict,
        external_jobserver=external,
    )
    if not name:
        return unknown
    tool = service.toolchains.get_tool(profile.toolset_id, name)
    program = Path(cache.get("CMAKE_MAKE_PROGRAM", ""))
    if not tool or not program.is_absolute() or "version" not in tool.methods:
        return unknown
    try:
        if not program.samefile(tool.path):
            return unknown
        if program not in versions:
            versions[program] = await tool.methods["version"]()
        match = re.match(r"^(\d+)\.(\d+)", versions[program])
    except (OSError, ToolchainError, ProcessError):
        return unknown
    if not match:
        return unknown
    return BuildRunner(
        runner="ninja" if name == "ninja" else "gnu_make",
        version=(int(match[1]), int(match[2])),
        jobserver_compatible=True,
        conflict=conflict,
        external_jobserver=external,
    )


@asynccontextmanager
async def admission(
    service: CMakeService,
    request: Request,
    profile: CMakeProfile | None = None,
    preset: str | None = None,
) -> AsyncGenerator[Permit | None]:
    """Reserve inside the mutation lock, always releasing it before waiting for capacity."""
    lock = (
        service.operation_lock if request.kind in ("configure", "build") else nullcontext()
    )
    resources = service.resources
    if not resources or resources.policy.mode != "manage":
        reservation = resources.reserve(request) if resources else nullcontext()
        async with lock:
            with reservation as decision:
                yield decision
        return
    deadline = asyncio.get_running_loop().time() + resources.policy.wait_seconds
    versions: dict[Path, str] = {}
    while True:
        async with AsyncExitStack() as stack:
            try:
                async with asyncio.timeout_at(deadline):
                    await stack.enter_async_context(lock)
                    decision = resources.capacity(request)
                    if not isinstance(decision, Deferred):
                        if profile:
                            runner = await build_runner(
                                service,
                                profile if preset is None else None,
                                profile.toolset_id,
                                versions,
                            )
                            request = replace(request, build=runner)
                        decision = stack.enter_context(resources.reserve(request))
            except TimeoutError as error:
                raise ResourceError(
                    "deadline",
                    f"Resource admission timed out after {resources.policy.wait_seconds:g}s. "
                    "No requested command started. Wait for other CMake operations to finish.",
                ) from error
            if not isinstance(decision, Deferred):
                yield decision
                return
        await resources.wait_for_change(decision.revision, deadline=deadline)
