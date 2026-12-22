"""One private GNU jobserver for each verified native build."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, ExitStack
import os
import tempfile
from uuid import uuid4

from .errors import ResourceError
from .os_resources import Platform, Slots


class TokenPool:
    """Count issued slots including the builder's implicit first slot."""

    def __init__(self, endpoint: str, initial: int, ceiling: int) -> None:
        """Retain the private endpoint only for the lifetime of the build."""
        self.endpoint = endpoint
        self.ceiling = ceiling
        self.slots = Slots(initial, initial)

    def configure(self, child_env: dict[str, str]) -> None:
        """Reject competing final launch options rather than overriding another pool."""
        if any(child_env.get(k) for k in ("MAKEFLAGS", "MFLAGS", "CMAKE_BUILD_PARALLEL_LEVEL")):
            raise ResourceError(
                "conflicting_flags",
                "Build did not start. Remove conflicting operator parallelism settings.",
            )
        child_env["MAKEFLAGS"] = f" -j --jobserver-auth={self.endpoint}"

    def transfer(self, delta: int) -> int:
        """Return the signed number of tokens actually transferred."""
        raise NotImplementedError

    async def resize(self, target: int) -> Slots:
        """Withdraw only available tokens. Retry pending reductions on subsequent ticks."""
        if not 1 <= target <= self.ceiling:
            raise ResourceError("invalid_policy", "Target exceeds the jobserver slot bounds.")
        issued = self.slots.issued
        if target != issued:
            issued += self.transfer(target - issued)
        self.slots = Slots(target, issued)
        return self.slots


class FifoPool(TokenPool):
    """Use a private POSIX FIFO with nonblocking reads and writes."""

    def __init__(self, path: str, initial: int, ceiling: int) -> None:
        """Open both ends so the server can issue tokens before the first reader."""
        super().__init__("fifo:" + path, initial, ceiling)
        # POSIX-only APIs are absent from the Windows os module.
        os.mkfifo(path, 0o600)  # pylint: disable=no-member
        flags = os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW  # pylint: disable=no-member
        self.fd = os.open(path, flags)

    def transfer(self, delta: int) -> int:
        """Write one byte per slot and never block on a busy reader."""
        try:
            if delta < 0:
                return -len(os.read(self.fd, -delta))
            return os.write(self.fd, b"+" * delta)
        except BlockingIOError:
            return 0


class SemaphorePool(TokenPool):
    """Expose a randomly named Windows semaphore to native build tools."""

    def __init__(self, initial: int, ceiling: int) -> None:
        """Use the current logon session and the process token's default DACL."""
        # As in process.host, import Windows-only extension modules on demand.
        # pylint: disable=c-extension-no-member
        import win32event  # pylint: disable=import-outside-toplevel

        self.events = win32event
        super().__init__("ForgeMCP_" + uuid4().hex, initial, ceiling)
        self.handle = win32event.CreateSemaphore(
            None,
            initial - 1,
            max(1, ceiling - 1),
            self.endpoint,
        )

    def transfer(self, delta: int) -> int:
        """Use zero-timeout waits for cooperative reductions."""
        # pylint: disable=c-extension-no-member
        try:
            if delta > 0:
                self.events.ReleaseSemaphore(self.handle, delta)
                return delta
            count = 0
            while count > delta and self.events.WaitForSingleObject(self.handle, 0) == 0:
                count -= 1
            return count
        except self.events.error as error:
            raise ResourceError("native_failure", "Cannot resize the build semaphore.") from error


@asynccontextmanager
async def open_pool(
    platform: Platform,
    initial: int,
    ceiling: int,
) -> AsyncGenerator[TokenPool]:
    """Keep the endpoint alive until the process session has finished draining."""
    if not 1 <= initial <= ceiling <= 1024:
        raise ResourceError("invalid_policy", "Use 1..1024 jobserver slots within the ceiling.")
    with ExitStack() as cleanup:
        if platform == "windows":
            semaphore = SemaphorePool(initial, ceiling)
            cleanup.callback(semaphore.handle.Close)
            yield semaphore
        else:
            directory = cleanup.enter_context(tempfile.TemporaryDirectory(prefix="forgemcp-"))
            if any(c.isspace() for c in directory):
                raise ResourceError("unsupported", "Use a whitespace-free TMPDIR for the FIFO.")
            fifo = FifoPool(os.path.join(directory, "jobs"), initial, ceiling)
            cleanup.callback(os.close, fifo.fd)
            if fifo.transfer(initial - 1) != initial - 1:
                raise ResourceError("native_failure", "Cannot initialize jobserver slots.")
            yield fifo
