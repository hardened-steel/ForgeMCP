"""Hold a child before its target code runs until resource placement succeeds."""

from __future__ import annotations

import asyncio
from collections.abc import Generator, Sequence
from contextlib import AsyncExitStack, contextmanager, ExitStack, suppress
import os
from pathlib import Path
import sys
from typing import Any, TYPE_CHECKING

import psutil

from forgemcp.diagnostics import display_value, os_error_reason
from forgemcp.resources.os_resources import (
    AfterSpawn,
    LinuxPlacement,
    ProcessGroup,
    WindowsPlacement,
)

from . import host
from .errors import ProcessStartError

if TYPE_CHECKING:
    from forgemcp.resources.service import Permit


GATE = """
import os, sys
fd = int(sys.argv[1])
ready = os.read(fd, 1)
os.close(fd)
if ready != b'1':
    os._exit(125)
try:
    os.execvp(sys.argv[2], sys.argv[2:])
except OSError:
    os._exit(126)
"""


class Placement:
    """Supply private spawn options and release exactly the child that was bound."""

    def __init__(self, group: ProcessGroup | None, permit: Permit | None) -> None:
        """Leave unmanaged launches untouched."""
        self.job = None
        self.stack = AsyncExitStack()
        self.group = group
        self.permit = permit
        self.native = group.placement if group else None
        self.options: dict[str, Any] = {}
        self.writer: int | None = None

    @contextmanager
    def command(
        self,
        executable: str | Path,
        arguments: Sequence[str],
    ) -> Generator[tuple[str | Path, ...]]:
        """Own both gate descriptors even if subprocess creation is cancelled."""
        with ExitStack() as stack:
            if isinstance(self.native, LinuxPlacement):
                reader, self.writer = os.pipe()
                stack.callback(os.close, reader)
                stack.callback(os.close, self.writer)
                self.options["pass_fds"] = (reader,)
                yield sys.executable, "-I", "-S", "-c", GATE, str(reader), executable, *arguments
            else:
                if isinstance(self.native, WindowsPlacement):
                    self.options["creationflags"] = 4  # CREATE_SUSPENDED
                yield executable, *arguments

    async def spawn(
        self,
        command: tuple[str | Path, ...],
        executable: str | Path,
        working_directory: Path,
        child_environment: dict[str, str],
    ) -> asyncio.subprocess.Process:
        """Create the target or its gate with the original command's pipes."""
        try:
            return await asyncio.create_subprocess_exec(
                *command,
                cwd=working_directory,
                env=child_environment,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **self.options,
            )
        except (OSError, asyncio.CancelledError) as error:
            if self.permit:
                self.permit.process_id = None
            if isinstance(error, asyncio.CancelledError):
                raise
            raise ProcessStartError(
                f"Cannot start executable {display_value(str(executable))}: "
                f"{os_error_reason(error)}. "
                "No process was started; check that the executable exists, is permitted to run, "
                "and has a native executable format supported by this host."
            ) from error

    async def bind(self, pid: int, stack: AsyncExitStack) -> None:
        """Attach the verified group or the ordinary Windows cleanup job before release."""
        if self.permit:
            self.group = await self.permit.bind(pid)
        if not self.group or isinstance(self.group.placement, AfterSpawn):
            self.job = host.process_job(pid)
        self.resume(pid)
        self.stack = stack.pop_all()

    async def terminate(self) -> None:
        """Terminate any remaining descendants without closing accounting handles."""
        if self.group:
            with suppress(OSError):
                await self.group.terminate()
        host.close_process_job(self.job)
        self.job = None

    async def close(self) -> None:
        """Finish tree cleanup before final sampling and release of the permit."""
        try:
            await self.terminate()
        finally:
            await self.stack.aclose()

    def resume(self, pid: int) -> None:
        """Allow target execution only after all required controls were verified."""
        if self.writer is not None:
            os.write(self.writer, b"1")
        elif isinstance(self.native, WindowsPlacement):
            # The Windows-only extension exports these calls at runtime.
            # pylint: disable=c-extension-no-member
            import win32api  # pylint: disable=import-outside-toplevel
            import win32process  # pylint: disable=import-outside-toplevel

            threads = psutil.Process(pid).threads()
            if len(threads) != 1:
                raise OSError("Cannot identify the suspended primary thread.")
            try:
                thread = win32api.OpenThread(2, False, threads[0].id)
                try:
                    if win32process.ResumeThread(thread) != 1:
                        raise OSError("Unexpected suspend count.")
                finally:
                    thread.Close()
            except win32api.error as error:
                raise OSError("Cannot resume the primary thread.") from error
