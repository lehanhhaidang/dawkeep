"""E2B: full Python with packages in a microVM of E2B's cloud (spec P3-05, item 1).

E2B's SDK brings its own HTTP stack and cannot take our guarded client, so this plugin only ever calls E2B's
fixed cloud address; a self-hosted E2B URL is not offered. Each run creates a sandbox and kills it afterwards,
and the sandbox also ends by itself shortly after the time limit if that call is lost.
"""

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
from e2b.exceptions import (
    AuthenticationException,
    RateLimitException,
    SandboxException,
    ServiceBusyException,
    TimeoutException,
)
from e2b_code_interpreter import Sandbox
from e2b_code_interpreter.models import OutputMessage

from enums.providers import FieldType, ProviderErrorKind
from enums.sandbox import SandboxErrorCode
from providers.sandbox.monty import checked
from services.providers.contracts import ConnectionCheck, CredentialValues, FormField
from services.sandbox.contracts import (
    RunResult,
    SandboxLimits,
    SandboxManifest,
    SandboxRun,
    StepResult,
    StepRun,
)
from services.sandbox.program import INPUTS, ITEMS, RESULT, SOURCE_NAME

logger = logging.getLogger(__name__)

DOMAIN = "e2b.app"
REQUEST_TIMEOUT_SECONDS = 15.0
KILL_TIMEOUT_SECONDS = 5.0
LIFETIME_SLACK_SECONDS = 30
"""How long past the run's time limit the sandbox may live if it is never killed."""
STEP_IN = "/tmp/dawkeep-in.json"
STEP_OUT = "/tmp/dawkeep-out.json"
"""Inside the microVM, which holds one run."""
STEP_SCRIPT = f"""\
import json, traceback
with open({STEP_IN!r}, encoding="utf-8") as _file:
    _step = json.load(_file)
_names = {{**_step["values"], "__name__": "__main__"}}
_answer = {{"result": "", "error": ""}}
try:
    exec(compile(_step["definition"], {SOURCE_NAME!r}, "exec"), _names)
    exec(compile(_step["call"], "<call>", "exec"), _names)
    _answer["result"] = _names[{RESULT!r}]
except BaseException:
    _answer["error"] = traceback.format_exc()
with open({STEP_OUT!r}, "w", encoding="utf-8") as _file:
    json.dump(_answer, _file, ensure_ascii=False)
"""
"""Runs a Code step's program and keeps its answer apart from what it prints."""
MANIFEST = SandboxManifest(
    name="e2b",
    label="E2B",
    description="Full Python with common data packages, in a microVM of E2B's cloud. The code and its output leave "
    "your server. Needs an E2B API key.",
    credential_schema=(
        FormField(name="api_key", label="API key", type=FieldType.SECRET, required=True, placeholder="e2b_…"),
    ),
    supports_internet=True,
    model_note="It is full Python with common data packages such as pandas and numpy.",
    limits_memory=False,
)


class _OutputLimitError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class _Unreachable:
    kind: ProviderErrorKind
    message: str


class _Output:
    def __init__(self, limit: int) -> None:
        self._left = limit
        self.stdout = ""
        self.stderr = ""

    def out(self, message: OutputMessage) -> None:
        self.stdout += self._taken(message.line)

    def err(self, message: OutputMessage) -> None:
        self.stderr += self._taken(message.line)

    def _taken(self, text: str) -> str:
        if len(text) > self._left:
            raise _OutputLimitError
        self._left -= len(text)
        return text


class E2BSandbox:
    def __init__(self, proxy_url: str | None = None, create: Callable[..., Any] = Sandbox.create) -> None:
        """`proxy_url` is the operator's egress proxy."""
        self._proxy_url = proxy_url
        self._create = create

    @property
    def manifest(self) -> SandboxManifest:
        return MANIFEST

    def run(self, run: SandboxRun) -> RunResult:
        return self._run(run)[0]

    def run_step(self, run: StepRun) -> StepResult:
        answer = self._within(run, lambda sandbox: _stepped(sandbox, run))
        if isinstance(answer, _Unreachable):
            return StepResult(error=answer.message, error_code=SandboxErrorCode.UNAVAILABLE)
        return answer

    def check_connection(self, credentials: CredentialValues) -> ConnectionCheck:
        result, kind = self._run(SandboxRun("print(1 + 1)", SandboxLimits(), credentials))
        if kind is not None:
            return ConnectionCheck(ok=False, error_kind=kind, message=result.stderr)
        return checked(result)

    def _run(self, run: SandboxRun) -> tuple[RunResult, ProviderErrorKind | None]:
        answer = self._within(run, lambda sandbox: _executed(sandbox, run))
        if isinstance(answer, _Unreachable):
            return RunResult(stderr=answer.message, error_code=SandboxErrorCode.UNAVAILABLE), answer.kind
        return answer, None

    def _within[T](self, run: SandboxRun | StepRun, work: Callable[[Any], T]) -> T | _Unreachable:
        """`work` with a microVM of its own, which is killed afterwards."""
        try:
            sandbox = self._create(
                timeout=run.limits.timeout_seconds + LIFETIME_SLACK_SECONDS,
                allow_internet_access=run.internet_access,
                api_key=run.credentials.get("api_key", ""),
                domain=DOMAIN,
                request_timeout=REQUEST_TIMEOUT_SECONDS,
                proxy=self._proxy_url,
            )
        except (SandboxException, AuthenticationException, ServiceBusyException, httpx.HTTPError) as error:
            return _unavailable(error)
        try:
            return work(sandbox)
        except (SandboxException, AuthenticationException, ServiceBusyException, httpx.HTTPError) as error:
            return _unavailable(error)
        finally:
            _kill(sandbox)


def _stepped(sandbox: Any, run: StepRun) -> StepResult:
    values = {ITEMS: run.items, INPUTS: run.inputs}
    work = {"definition": run.program.definition, "call": run.program.call, "values": values}
    sandbox.files.write(STEP_IN, json.dumps(work, ensure_ascii=False))
    ran = _executed(sandbox, SandboxRun(STEP_SCRIPT, run.limits, run.credentials, run.internet_access))
    printed = ran.stdout + ran.stderr
    if ran.error_code is SandboxErrorCode.ERROR:
        # The script catches what the code raises, so its own failure is about the machine: no memory or disk left.
        return StepResult(printed=ran.stdout, error=ran.stderr, error_code=ran.error_code, duration_ms=ran.duration_ms)
    if ran.error_code is not None:
        return StepResult(printed=printed, error_code=ran.error_code, duration_ms=ran.duration_ms)
    answer = json.loads(sandbox.files.read(STEP_OUT))
    if answer["error"]:
        error = answer["error"][: run.limits.output_chars]
        return StepResult(printed=printed, error=error, error_code=SandboxErrorCode.ERROR, duration_ms=ran.duration_ms)
    result = str(answer["result"])
    if len(result.encode()) > run.max_result_bytes:
        return StepResult(printed=printed, error_code=SandboxErrorCode.RESULT_LIMIT, duration_ms=ran.duration_ms)
    return StepResult(result=result, printed=printed, duration_ms=ran.duration_ms)


def _executed(sandbox: Any, run: SandboxRun) -> RunResult:
    output = _Output(run.limits.output_chars)
    started = time.monotonic()
    result, code = "", None
    try:
        execution = sandbox.run_code(
            run.code, on_stdout=output.out, on_stderr=output.err, timeout=run.limits.timeout_seconds
        )
        result = (execution.text or "")[: run.limits.output_chars]
        if execution.error is not None:
            code = SandboxErrorCode.ERROR
            output.stderr += f"{execution.error.traceback}"
    except _OutputLimitError:
        code = SandboxErrorCode.OUTPUT_LIMIT
    except TimeoutException:
        code = SandboxErrorCode.TIMEOUT
    return RunResult(
        stdout=output.stdout,
        stderr=output.stderr[: run.limits.output_chars],
        result=result,
        error_code=code,
        duration_ms=int((time.monotonic() - started) * 1000),
    )


def _kill(sandbox: Any) -> None:
    try:
        sandbox.kill(request_timeout=KILL_TIMEOUT_SECONDS)
    except (SandboxException, AuthenticationException, ServiceBusyException, httpx.HTTPError):
        logger.warning("An E2B sandbox could not be killed; it ends by itself at its time limit")


def _unavailable(error: Exception) -> _Unreachable:
    kind, reason = ProviderErrorKind.UNAVAILABLE, "It could not be reached."
    if isinstance(error, AuthenticationException):
        kind, reason = ProviderErrorKind.AUTH, "It rejected the API key."
    elif isinstance(error, RateLimitException):
        kind, reason = ProviderErrorKind.RATE_LIMIT, "It is rate limiting requests."
    logger.warning("E2B could not run code: %s", type(error).__name__)
    return _Unreachable(kind, f"The code sandbox is unavailable. {reason}")
