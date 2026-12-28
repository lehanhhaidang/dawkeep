"""Enumerations of the code sandbox slice (spec P3-05)."""

from enum import StrEnum


class SandboxErrorCode(StrEnum):
    TIMEOUT = "sandbox_timeout"
    MEMORY = "sandbox_memory"
    OUTPUT_LIMIT = "sandbox_output_limit"
    RESULT_LIMIT = "sandbox_result_limit"
    """A Code step gave back more data than a step may hold."""
    ERROR = "sandbox_error"
    """The code itself failed; its traceback is in `stderr`."""
    UNAVAILABLE = "sandbox_unavailable"
