"""Recheck the CMake runner and build inputs under the admission lock."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import os
from pathlib import Path
import re
from typing import TYPE_CHECKING

from forgemcp.process.errors import ProcessError
from forgemcp.resources.errors import LaunchDeferred
from forgemcp.resources.models import BuildRunner
from forgemcp.toolchain.errors import ToolchainError

from .errors import CMakeError
from .file_api import generation, read_generation
from .models import CMakeBuildResult, CMakeProfile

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
async def build_inputs(
    service: CMakeService,
    profile: CMakeProfile,
    result: CMakeBuildResult,
) -> AsyncGenerator[None]:
    """Preserve the confirmed baseline when transient pressure prevented a launch."""
    previous = None
    try:
        if profile.build_directory is not None:
            service.inputs[profile.build_directory].verify(
                service.project_root,
                service.storage_root,
            )
            await service.publish_configurations()
            previous = generation(service.build_path(profile.build_directory))
        yield
    except LaunchDeferred:
        raise
    except BaseException:
        await finish_build(service, profile, previous, False, result)
        raise
    await finish_build(service, profile, previous, True, result)


async def finish_build(
    service: CMakeService,
    profile: CMakeProfile,
    previous: str | None,
    completed: bool,
    result: CMakeBuildResult,
) -> None:
    """Publish the final build generation while holding the command lock."""
    try:
        context = profile.compilation_context
        if context is not None:
            service.configurations[context.id] = context
        if profile.build_directory is not None:
            service.inputs[profile.build_directory].verify(
                service.project_root,
                service.storage_root,
            )
            if (
                not completed
                or generation(service.build_path(profile.build_directory)) is None
            ):
                service.inputs[profile.build_directory].current = False
            if completed:
                snapshot = read_generation(
                    service.build_path(profile.build_directory),
                    previous,
                    service.project_root,
                    service.storage_root,
                )
                if snapshot is not None:
                    service.inputs[profile.build_directory] = snapshot
    except (CMakeError, OSError) as error:
        if profile.build_directory is not None:
            service.inputs[profile.build_directory].current = False
        result.error = result.error or str(error)
    finally:
        await service.publish_configurations(refresh=completed)
