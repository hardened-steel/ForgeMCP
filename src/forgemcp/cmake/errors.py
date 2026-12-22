"""Expected CMake configuration and operation errors."""

from forgemcp.diagnostics import display_value, os_error_reason
from forgemcp.process.errors import ProcessStartError
from forgemcp.workspace.path import WorkspacePath


class CMakeError(Exception):
    """Invalid profiles, execution paths, unavailable tools, or unusable build metadata."""


def start_failure(executable: WorkspacePath, cwd: WorkspacePath, error: ProcessStartError) -> str:
    """Describe a direct test launch failure using only the supplied workspace paths."""
    if error.process_id is not None:
        return str(error)
    return (
        f"Cannot start executable={display_value(str(executable))} "
        f"with cwd={display_value(str(cwd))}."
        + (
            f" {os_error_reason(error.__cause__)}."
            if isinstance(error.__cause__, OSError)
            else ""
        )
        + " Check that it is an executable program for this operating system "
        "and that execution is permitted."
    )


def validate_arguments(arguments: list[str]) -> None:
    """Reject arguments the operating system cannot pass to a test executable."""
    for index, value in enumerate(arguments):
        if "\0" in value:
            raise CMakeError(
                f"arguments[{index}] contains NUL. Pass literal strings without NUL."
            )
