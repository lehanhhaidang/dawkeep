"""One run of untrusted Python in Monty.

Invariants:
- Every run gets a fresh worker process and interpreter; nothing survives between runs.
- No host function, mount, or OS handler is passed in, so the code has no files, network, or environment.
- A Code step's data goes in as values, never as code (spec W13).
- The value of the last expression is turned into text and cut inside the interpreter, under its memory limit,
  so a huge value never reaches this process.
"""

import ast
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from pydantic_monty import (
    CollectStreams,
    Monty,
    MontyCrashedError,
    MontyError,
    MontyRuntimeError,
    MontySession,
    MontySyntaxError,
    ResourceLimits,
)

RESULT_NAME = "_dawkeep_result"
TIMEOUT = "sandbox_timeout"
MEMORY = "sandbox_memory"
OUTPUT_LIMIT = "sandbox_output_limit"
RESULT_LIMIT = "sandbox_result_limit"
ERROR = "sandbox_error"
MEGABYTE = 1024 * 1024
OUTPUT_SLACK_BYTES = 64 * 1024
"""Room for the collector's own overhead per printed piece."""


@dataclass(frozen=True, slots=True)
class Limits:
    timeout_seconds: float
    memory_mb: int
    output_chars: int


@dataclass(frozen=True, slots=True)
class Finished:
    stdout: str
    stderr: str
    result: str
    error_code: str | None
    duration_ms: int


class _Output:
    """Printed text. The collector stops the run past a byte cap; the character limit is applied afterwards."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.cap = limit * 4 + OUTPUT_SLACK_BYTES
        self.collector = CollectStreams(max_bytes=self.cap)

    def text(self, stream: str) -> str:
        return "".join(text for name, text in self.collector.output if name == stream)

    @property
    def over(self) -> bool:
        return sum(len(text) for _, text in self.collector.output) > self.limit


@dataclass(frozen=True, slots=True)
class Snippets:
    """A workflow's Code step: its code as a function, and the call that leaves its answer in `result_name`."""

    definition: str
    call: str
    values: Mapping[str, str]
    result_name: str


def run(pool: Monty, code: str, limits: Limits) -> Finished:
    """Never raises for anything the code does. Raises `TimeoutError` when no worker is free in time."""
    return _run(pool, limits, lambda session, output: _evaluated(session, code, output))


def run_step(pool: Monty, step: Snippets, limits: Limits, max_result_bytes: int) -> Finished:
    """As `run`. What the code printed on either stream is in `stdout`, and `stderr` holds only its error. The answer
    is whole or missing: past `max_result_bytes` it becomes an error."""
    finished = _run(pool, limits, lambda session, output: _called(session, step, output), whole=True)
    if len(finished.result.encode()) > max_result_bytes:
        return replace(finished, result="", error_code=RESULT_LIMIT)
    return finished


def _run(pool: Monty, limits: Limits, work: Callable[[MontySession, _Output], str], *, whole: bool = False) -> Finished:
    output = _Output(limits.output_chars)
    started = time.monotonic()
    result, error_code, problem = "", None, ""
    try:
        with pool.checkout(
            limits=ResourceLimits(
                max_feed_duration_secs=limits.timeout_seconds,
                max_total_sleep_secs=limits.timeout_seconds,
                max_memory=limits.memory_mb * MEGABYTE,
            )
        ) as session:
            result = work(session, output)
    except MontyError as error:
        error_code, problem = _failure(error, output)
    if output.over:
        result, error_code, problem = "" if whole else result, OUTPUT_LIMIT, ""
    printed = "".join(text for _, text in output.collector.output) if whole else output.text("stdout")
    errors = problem if whole else output.text("stderr") + problem
    return Finished(
        stdout=printed[: limits.output_chars],
        stderr=errors[: limits.output_chars],
        result=result,
        error_code=error_code,
        duration_ms=int((time.monotonic() - started) * 1000),
    )


def _called(session: MontySession, step: Snippets, output: _Output) -> str:
    session.feed_run(step.definition, print_callback=output.collector)
    session.feed_run(step.call, inputs=dict(step.values), print_callback=output.collector)
    answer = session.feed_run(step.result_name, print_callback=output.collector)
    return answer if isinstance(answer, str) else ""


def _evaluated(session: MontySession, code: str, output: _Output) -> str:
    named = with_named_result(code)
    session.feed_run(named or code, print_callback=output.collector)
    if named is None:
        return ""
    shown = session.feed_run(
        f"'' if {RESULT_NAME} is None else repr({RESULT_NAME})[:{output.limit}]", print_callback=output.collector
    )
    return shown if isinstance(shown, str) else ""


def with_named_result(code: str) -> str | None:
    """`code` with its last expression assigned to a name, on the same line; None when it does not end in one.

    Only parses; invalid code is left for the interpreter to report.
    """
    try:
        body = ast.parse(code).body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    if not body or not isinstance(body[-1], ast.Expr):
        return None
    last = body[-1]
    lines = code.encode().splitlines(keepends=True)
    start = sum(len(line) for line in lines[: last.lineno - 1]) + last.col_offset
    end = sum(len(line) for line in lines[: (last.end_lineno or 1) - 1]) + (last.end_col_offset or 0)
    raw = code.encode()
    return f"{raw[:start].decode()}{RESULT_NAME} = ({raw[start:end].decode()}\n){raw[end:].decode()}"


def _failure(error: MontyError, output: _Output) -> tuple[str, str]:
    if isinstance(error, MontyCrashedError):
        return (TIMEOUT, "") if error.timed_out else (ERROR, "The interpreter stopped unexpectedly.")
    message = str(error)
    if message.startswith("TimeoutError: ") and "limit exceeded" in message:
        return TIMEOUT, ""
    if message.startswith("MemoryError: memory limit exceeded"):
        return (OUTPUT_LIMIT if message.endswith(f"> {output.cap} bytes") else MEMORY), ""
    if isinstance(error, MontyRuntimeError | MontySyntaxError):
        return ERROR, error.display().replace(f"{RESULT_NAME} = (", "")
    return ERROR, f"{type(error.exception()).__name__}: {error}"
