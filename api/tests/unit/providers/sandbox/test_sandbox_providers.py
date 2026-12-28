"""The Monty client and the E2B plugin (spec P3-05, items 1, 5, and 7). No call leaves the machine."""

import contextlib
import io
import json
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from e2b.exceptions import AuthenticationException, RateLimitException, SandboxException, TimeoutException

from enums.providers import ProviderErrorKind
from enums.sandbox import SandboxErrorCode
from providers.sandbox.e2b import E2BSandbox
from providers.sandbox.monty import MontySandbox
from services.sandbox.contracts import SandboxLimits, SandboxRun, StepRun
from services.sandbox.program import answers, program

URL = "http://sandbox:8090"
RUN = SandboxRun("print(1)", SandboxLimits(5, 128, 20), {"api_key": "e2b_key"})
ANSWER = {"stdout": "2\n", "stderr": "", "result": "", "error_code": None, "duration_ms": 3}


def monty(tmp_path: Path, status: int = 200, body: object = ANSWER) -> tuple[MontySandbox, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    (tmp_path / "key").write_text("shared-key\n", encoding="utf-8")
    return MontySandbox(URL, None, tmp_path / "key", httpx.MockTransport(answer)), seen


def test_monty_sends_the_limits_with_the_shared_key(tmp_path) -> None:
    sandbox, seen = monty(tmp_path)

    result = sandbox.run(RUN)

    assert (result.stdout, result.error_code) == ("2\n", None)
    assert seen[0].headers["authorization"] == "Bearer shared-key"
    assert json.loads(seen[0].content) == {
        "code": "print(1)",
        "timeout_seconds": 5,
        "memory_mb": 128,
        "output_chars": 20,
    }
    assert sandbox.check_connection({}).ok


def test_monty_is_unavailable_without_a_service_key_or_usable_answer(tmp_path) -> None:
    unset = MontySandbox(None, None, tmp_path / "none")
    no_key = MontySandbox(URL, None, tmp_path / "none")
    broken = [monty(tmp_path, status)[0] for status in (401, 500, 503)]
    odd, _ = monty(tmp_path, body={"unexpected": True})

    for sandbox in (unset, no_key, odd, *broken):
        assert sandbox.run(RUN).error_code is SandboxErrorCode.UNAVAILABLE
        assert not sandbox.check_connection({}).ok


class FakeMicroVM:
    def __init__(
        self,
        *,
        printed: tuple[str, ...] = (),
        error: Exception | None = None,
        text: str | None = None,
        failure: Any = None,
    ) -> None:
        self.printed, self.error = printed, error
        self.execution = SimpleNamespace(text=text, error=failure)
        self.killed = 0
        self.timeout: float | None = None

    def run_code(self, code: str, *, on_stdout: Any, on_stderr: Any, timeout: float) -> Any:
        self.timeout = timeout
        for line in self.printed:
            on_stdout(SimpleNamespace(line=line))
        if self.error is not None:
            raise self.error
        return self.execution

    def kill(self, **_options: Any) -> None:
        self.killed += 1


def e2b(vm: FakeMicroVM | Exception) -> tuple[E2BSandbox, list[dict[str, Any]]]:
    created: list[dict[str, Any]] = []

    def create(**options: Any) -> FakeMicroVM:
        created.append(options)
        if isinstance(vm, Exception):
            raise vm
        return vm

    return E2BSandbox(None, create), created


def test_e2b_runs_in_a_fresh_microvm_without_internet_and_kills_it() -> None:
    vm = FakeMicroVM(printed=("2\n",), text="4")
    sandbox, created = e2b(vm)

    result = sandbox.run(RUN)

    assert (result.stdout, result.result, result.error_code) == ("2\n", "4", None)
    [options] = created
    assert (options["allow_internet_access"], options["domain"], options["api_key"]) == (False, "e2b.app", "e2b_key")
    assert (vm.timeout, options["timeout"], vm.killed) == (5, 35, 1)


@pytest.mark.parametrize(
    ("vm", "code"),
    [
        (FakeMicroVM(printed=("x" * 15, "y" * 15)), SandboxErrorCode.OUTPUT_LIMIT),
        (FakeMicroVM(error=TimeoutException("slow")), SandboxErrorCode.TIMEOUT),
        (FakeMicroVM(failure=SimpleNamespace(traceback="NameError: x")), SandboxErrorCode.ERROR),
    ],
)
def test_e2b_limits_and_failures_still_kill_the_microvm(vm, code) -> None:
    result = e2b(vm)[0].run(RUN)

    assert result.error_code is code
    assert vm.killed == 1


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (AuthenticationException("bad key e2b_key"), ProviderErrorKind.AUTH),
        (RateLimitException("slow down"), ProviderErrorKind.RATE_LIMIT),
        (SandboxException("down"), ProviderErrorKind.UNAVAILABLE),
        (httpx.ConnectError("no route"), ProviderErrorKind.UNAVAILABLE),
    ],
)
def test_e2b_being_unavailable_never_raises_or_shows_the_key(error, kind) -> None:
    sandbox, _ = e2b(error)

    result, check = sandbox.run(RUN), sandbox.check_connection({"api_key": "e2b_key"})

    assert result.error_code is SandboxErrorCode.UNAVAILABLE
    assert "e2b_key" not in result.stderr
    assert (check.ok, check.error_kind) == (False, kind)


def step_run(code: str, *, max_result_bytes: int = 1_000) -> StepRun:
    limits = SandboxLimits(5, 128, 200)
    items = '[{"n": 1}, {"n": 2}]'
    return StepRun(program(code, each=True), items, '{"by": 3}', max_result_bytes, limits, {"api_key": "e2b_key"})


class StepMicroVM:
    """Runs the script for real, with the machine's files in memory."""

    def __init__(self) -> None:
        self.stored: dict[str, str] = {}
        self.files = SimpleNamespace(write=self.stored.__setitem__, read=self.stored.__getitem__)
        self.killed = 0

    def run_code(self, code: str, *, on_stdout: Any, on_stderr: Any, timeout: float) -> Any:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            exec(code, {"open": self._open})  # noqa: S102 - the provider's own script, with the test's own code
        if printed.getvalue():
            on_stdout(SimpleNamespace(line=printed.getvalue()))
        return SimpleNamespace(text=None, error=None)

    @contextlib.contextmanager
    def _open(self, path: str, mode: str = "r", encoding: str = "") -> Generator[io.StringIO]:
        assert encoding == "utf-8"
        file = io.StringIO(self.stored[path] if mode == "r" else "")
        yield file
        if mode == "w":
            self.stored[path] = file.getvalue()

    def kill(self, **_options: Any) -> None:
        self.killed += 1


def test_e2b_runs_a_code_step_with_its_data_in_files() -> None:
    vm = StepMicroVM()
    sandbox, _ = e2b(vm)  # pyrefly: ignore[bad-argument-type]

    result = sandbox.run_step(step_run("print('hi')\nreturn {'n': data['n'] * inputs['by']}"))
    failed = sandbox.run_step(step_run("return 1 / 0"))
    large = sandbox.run_step(step_run("return 'x' * 2_000"))

    assert (answers(result.result), result.printed, result.error_code) == ([{"n": 3}, {"n": 6}], "hi\nhi\n", None)
    assert failed.error_code is SandboxErrorCode.ERROR
    assert "ZeroDivisionError" in failed.error
    assert (large.result, large.error_code) == ("", SandboxErrorCode.RESULT_LIMIT)
    assert vm.killed == 3


def test_a_code_step_never_raises_for_an_unreachable_sandbox(tmp_path) -> None:
    unset = MontySandbox(None, None, tmp_path / "none")
    cloud, _ = e2b(AuthenticationException("bad key e2b_key"))

    for sandbox in (unset, monty(tmp_path, 503)[0], cloud):
        result = sandbox.run_step(step_run("return data"))
        assert result.error_code is SandboxErrorCode.UNAVAILABLE
        assert "e2b_key" not in result.error
