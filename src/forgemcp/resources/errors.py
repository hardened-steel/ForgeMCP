"""Actionable resource admission and enforcement failures."""

from forgemcp.process.errors import ProcessError

from .models import Deferred
from .os_resources import Control


class ResourceError(ProcessError):
    """Report a policy or control failure without exposing native launch data."""

    def __init__(
        self,
        reason: str,
        message: str,
        *,
        control: Control | None = None,
        process_id: int | None = None,
    ) -> None:
        """Keep command provenance separate from the sanitized explanation."""
        super().__init__(message)
        self.reason = reason
        self.control = control
        self.process_id = process_id


class LaunchDeferred(ResourceError):
    """Signal a transient admission refusal exclusively before process creation."""

    def __init__(self, decision: Deferred) -> None:
        """Preserve the refusal across toolchain adapters without exposing launch arguments."""
        super().__init__(
            decision.reason,
            "Resource conditions changed. No process started. "
            "Wait for a fresh sample and sufficient free memory.",
        )
        self.decision = decision
