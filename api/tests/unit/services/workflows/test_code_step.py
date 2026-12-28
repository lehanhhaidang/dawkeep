"""The Code step from version 2 on, with the real interpreter (spec W13)."""

from collections.abc import Callable, Generator
from dataclasses import replace
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest

from adapters.crypto.credential_cipher import AesGcmCredentialCipher
from adapters.workflows.steps import SandboxWorkflowCode
from domain.workflows.graph import Edge, Graph, Node
from enums.audit import AuditAction
from enums.workflows import NodeType
from libs.caller import WorkspaceId
from providers.registry import SandboxCatalog
from services.audit.contracts import NewAuditEvent
from services.sandbox.contracts import CodeSandbox, SandboxLimits
from services.sandbox.service import CodeSandboxService
from services.workflows.run_contracts import NodeFailedError, NodeResult, RunLimits, WorkflowRunId
from services.workflows.steps import Step, StepTools, run_step
from tests.fakes.providers import InMemoryCredentialStore
from tests.fakes.sandbox import running_sandbox

SOURCE = {"node_key": "start", "port": "out", "path": ["body"]}
type RunCode = Callable[..., NodeResult]


@pytest.fixture(scope="module")
def sandbox() -> Generator[CodeSandbox]:
    with pytest.MonkeyPatch.context() as patch, running_sandbox(patch) as running:
        yield running


@pytest.fixture
def events() -> list[NewAuditEvent]:
    return []


@pytest.fixture
def run_code(sandbox, events) -> RunCode:
    def run(code: str, body: Any, *, limits: SandboxLimits | None = None, scope: Any = None, **settings: Any) -> Any:
        max_bytes = settings.pop("max_bytes", 16 * 1024 * 1024)
        service = CodeSandboxService(
            SandboxCatalog([sandbox]),
            Mock(get=lambda _: None),
            InMemoryCredentialStore(),
            AesGcmCredentialCipher(b"s" * 32),
            limits or SandboxLimits(),
        )
        code_port = SandboxWorkflowCode(service, Mock(record=events.append), max_bytes)
        tools = StepTools(Mock(), Mock(), Mock(), RunLimits(50, 30, 1, max_body_bytes=max_bytes), code=code_port)
        step = Step(
            WorkspaceId(uuid4()),
            WorkflowRunId(uuid4()),
            "code",
            NodeType.CODE,
            {"source": SOURCE, "code": code, **settings},
            {"start": {"body": body}, **(scope or {})},
            version=2,
        )
        return run_step(step, tools)

    return run


def items(result: NodeResult) -> list[Any]:
    return [row["json"] for row in result.outputs["items"]]


ROWS = [{"n": 1}, {"n": 2}, {"n": 3}]


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("return [{'d': row['n'] * 2} for row in data]", [{"d": 2}, {"d": 4}, {"d": 6}]),
        ("return data[:1]", [{"n": 1}]),
        ("return {'total': sum(row['n'] for row in data)}", [{"total": 6}]),
        ("import math\ndef half(n):\n    return math.floor(n / 2)\nreturn {'h': half(data[2]['n'])}", [{"h": 1}]),
        ("x = 1", []),
        ("return []", []),
    ],
)
def test_what_the_code_returns_becomes_the_items(run_code, code, expected) -> None:
    result = run_code(code, ROWS)

    assert items(result) == expected
    assert (result.outputs["count"], result.outputs["received"]) == (len(expected), 3)


def test_once_per_item_drops_what_returns_nothing(run_code) -> None:
    result = run_code("if data['n'] != 2:\n    return {'n': data['n'] * 10}", ROWS, mode="item")

    assert items(result) == [{"n": 10}, {"n": 30}]
    assert [row["sources"][0]["index"] for row in result.outputs["items"]] == [0, 2]


@pytest.mark.parametrize(
    ("code", "sources"),
    [("return data", [[0], [1], [2]]), ("return {}", [[0, 1, 2]]), ("return data[:2]", [[], []])],
)
def test_items_name_their_sources_when_the_counts_tell(run_code, code, sources) -> None:
    rows = run_code(code, ROWS).outputs["items"]

    assert [[source["index"] for source in row["sources"]] for row in rows] == sources


def test_printed_text_stays_out_of_the_items(run_code) -> None:
    result = run_code("print('rows', len(data))\nreturn {'ok': True}", ROWS)

    assert items(result) == [{"ok": True}]
    assert result.outputs["printed"] == "rows 3\n"


def test_one_object_counts_as_one_item_and_no_items_run_nothing(run_code, events) -> None:
    assert items(run_code("return {'name': data[0]['name']}", {"name": "HÃ "})) == [{"name": "HÃ "}]
    events.clear()
    assert run_code("return 1 / 0", []).outputs["items"] == []
    assert events == []


def test_values_of_other_steps_keep_their_type(run_code) -> None:
    inputs = {"rate": "{{rate.json}}", "text": "x{{rate.json.by}}"}

    result = run_code("return inputs", ROWS, inputs=inputs, scope={"rate": {"json": {"by": 2}}})

    assert items(result) == [{"rate": {"by": 2}, "text": "x2"}]
    with pytest.raises(NodeFailedError) as failed:
        run_code("return inputs", ROWS, inputs={"rate": "{{rate.json}}"})
    assert failed.value.code == "variable_missing"


def test_items_of_another_step_arrive_as_plain_objects(sandbox) -> None:
    kept = Node("kept", NodeType.FILTER, "", {}, {})
    code = Node("code", NodeType.CODE, "", {}, {}, version=2)
    graph = Graph((kept, code), (Edge("kept", "out", "code"),))
    port = Mock()
    port.run.return_value = Mock(values=[None], printed="")
    row = {"id": "a", "json": {"n": 1}, "sources": []}
    step = Step(
        WorkspaceId(uuid4()),
        WorkflowRunId(uuid4()),
        "code",
        NodeType.CODE,
        {"source": SOURCE, "code": "return None", "inputs": {"kept": "{{kept.items}}"}},
        {"start": {"body": ROWS}, "kept": {"items": [row]}},
        version=2,
        graph=graph,
    )

    run_step(step, StepTools(Mock(), Mock(), Mock(), RunLimits(50, 30, 1), code=port))

    assert port.run.call_args.args[2].inputs == {"kept": [{"n": 1}]}


def test_data_far_above_the_print_limit_passes(run_code) -> None:
    rows = [{"text": "á»‡" * 300} for _ in range(2_000)]

    assert items(run_code("return data", rows)) == rows


@pytest.mark.parametrize(
    ("code", "error", "message"),
    [
        ("a = 1\nb = a / 0", "sandbox_error", "Line 2\n    b = a / 0"),
        ("def f(:\n    pass", "sandbox_error", "Line 1\n"),
        ("while True: pass", "sandbox_timeout", "time limit"),
        ("x = [0] * 10**9", "sandbox_memory", "memory"),
        ("while True: print('spam')", "sandbox_output_limit", "printed more"),
        ("return 5", "output_type_mismatch", "Item 1: expected object, received int"),
        ("return [{}, 'a']", "output_type_mismatch", "Item 2: expected object, received str"),
        ("return {'a': {1, 2}}", "output_type_mismatch", "set is not JSON serializable"),
        ("return {'a': float('nan')}", "output_type_mismatch", "NaN"),
    ],
)
def test_failures_say_what_and_where(run_code, code, error, message) -> None:
    with pytest.raises(NodeFailedError) as failed:
        run_code(code, ROWS, limits=SandboxLimits(1, 64, 1_000))

    assert failed.value.code == error
    assert message in failed.value.message
    assert "_dawkeep" not in failed.value.message


def test_a_failure_keeps_what_was_printed(run_code) -> None:
    for code in ("print('so far')\nreturn 1 / 0", "print('so far')\nreturn 5"):
        with pytest.raises(NodeFailedError) as failed:
            run_code(code, ROWS)
        assert failed.value.message.endswith("Printed:\nso far")


def test_items_are_checked_and_named_in_errors(run_code) -> None:
    schema = {"type": "object", "properties": {"n": {"type": "string"}}}
    with pytest.raises(NodeFailedError, match="output_type_mismatch") as failed:
        run_code("return data", ROWS, output_schema=schema)
    assert failed.value.message == "Item 1: /n: expected string, received integer"
    with pytest.raises(NodeFailedError) as failed:
        run_code("return [data]", ROWS, mode="item")
    assert failed.value.message == "Item 1: expected object, received list"
    with pytest.raises(NodeFailedError) as failed:
        run_code("return {'a': {1}} if data['n'] == 2 else data", ROWS, mode="item")
    assert failed.value.message.startswith("Item 2: ")


def test_too_large_a_result_is_refused(run_code) -> None:
    with pytest.raises(NodeFailedError) as failed:
        run_code("return {'text': 'x' * 10_000}", ROWS, max_bytes=5_000)
    assert failed.value.code == "payload_limit_exceeded"


def test_the_audit_log_gets_the_code_and_not_the_data(run_code, events) -> None:
    run_code("return data", [{"secret": "s3cret"}], mode="item")
    with pytest.raises(NodeFailedError):
        run_code("return 1 / 0", [{"secret": "s3cret"}])

    assert [event.action for event in events] == [AuditAction.TOOL_CALL_SUCCEEDED, AuditAction.TOOL_CALL_FAILED]
    assert events[0].arguments == {"code": "return data"}
    assert "s3cret" not in str(events)
    assert events[0].arguments_hash


def test_without_a_sandbox_the_step_says_so(run_code) -> None:
    tools = StepTools(Mock(), Mock(), Mock(), RunLimits(50, 30, 1))
    step = Step(
        WorkspaceId(uuid4()),
        WorkflowRunId(uuid4()),
        "code",
        NodeType.CODE,
        {"source": SOURCE, "code": "return data"},
        {"start": {"body": ROWS}},
        version=2,
    )
    with pytest.raises(NodeFailedError, match="sandbox_unavailable"):
        run_step(step, tools)
    with pytest.raises(NodeFailedError, match="collection_expected"):
        run_step(replace(step, scope={"start": {"body": "text"}}), tools)
