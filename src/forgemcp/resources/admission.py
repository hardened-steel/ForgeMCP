"""Share one resource deadline across reservations and pre-spawn retries."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack, nullcontext
from dataclasses import dataclass

from .errors import LaunchDeferred, ResourceError
from .models import Deferred, Request
from .service import Permit, ResourceService


@dataclass
class Admission:
    """Track one command's admission until ProcessService takes over its timeout."""

    resources: ResourceService | None
    request: Request
    deadline: float | None = None
    last: Deferred | None = None

    def timeout_error(self) -> ResourceError:
        """Explain the latest refusal even if the deadline expired acquiring a lock."""
        assert self.resources
        message = f"Resource admission timed out after {self.resources.policy.wait_seconds:g}s. "
        if self.last:
            message += f"Last refusal ({self.last.reason}). "
            if self.last.headroom_bytes is not None and self.last.reason in ("memory", "commit"):
                message += (
                    f"Required {self.last.required_bytes} bytes, "
                    f"available {self.last.headroom_bytes} bytes. "
                )
        recovery = "Free memory or wait for other CMake operations or clangd sessions to finish."
        if self.last and self.last.reason == "stale":
            recovery = "Wait for a fresh sample or ask the operator to check resource monitoring."
        return ResourceError("deadline", message + "No process started. " + recovery)

    async def wait(self, refusal: Deferred) -> None:
        """Retain the latest cause across both telemetry waits and lock reacquisition."""
        assert self.resources and self.deadline is not None
        self.last = refusal
        try:
            await self.resources.wait_for_change(refusal.revision, deadline=self.deadline)
        except ResourceError as error:
            if error.reason != "deadline":
                raise
            raise self.timeout_error() from error

    async def run[T](
        self,
        start: Callable[[Permit | None], Awaitable[T]],
        *,
        lock: asyncio.Lock | None = None,
        prepare: Callable[[], Awaitable[Request]] | None = None,
    ) -> T:
        """Release reservations and the operation lock before waiting for a new revision."""
        service = self.resources
        if not service or service.policy.mode != "manage":
            reservation = service.reserve(self.request) if service else nullcontext()
            async with lock or nullcontext():
                with reservation as permit:
                    return await start(permit)

        loop = asyncio.get_running_loop()
        if self.deadline is None:
            self.deadline = loop.time() + service.policy.wait_seconds
        while True:
            if loop.time() >= self.deadline:
                raise self.timeout_error()
            timer = asyncio.timeout_at(self.deadline)
            try:
                async with timer, AsyncExitStack() as stack:
                    if lock:
                        await stack.enter_async_context(lock)
                    if prepare:
                        capacity = service.capacity(self.request)
                        if isinstance(capacity, Deferred):
                            raise LaunchDeferred(capacity)
                        self.request = await prepare()
                    decision = stack.enter_context(service.reserve(self.request))
                    if isinstance(decision, Deferred):
                        raise LaunchDeferred(decision)
                    decision.admission_timer = timer
                    return await start(decision)
            except LaunchDeferred as error:
                if timer.when() is None or error.process_id is not None:
                    raise
                await self.wait(error.decision)
            except TimeoutError as error:
                if timer.when() is None or loop.time() < self.deadline:
                    raise
                raise self.timeout_error() from error
