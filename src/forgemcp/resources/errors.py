"""Actionable resource admission and enforcement failures."""

from forgemcp.process.errors import ProcessError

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
