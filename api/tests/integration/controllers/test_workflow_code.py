"""Code steps in a run, from the editor's API to the interpreter (spec W13)."""

from collections.abc import Generator
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from adapters.workflows.steps import SandboxWorkflowCode
from extensions.application_services import ApplicationServices
from providers.registry import SandboxCatalog
from services.workflows.runs import WorkflowRunService
from tests.fakes.sandbox import running_sandbox
from tests.integration.controllers.test_workflow_runs import InlineRuns, by_key, edge, node, run, setup, workflow

BODY = {"node_key": "start", "port": "out", "path": ["body"]}
ROWS = {**BODY, "path": ["body", "rows"]}


@pytest.fixture
def csrf(client: TestClient, monkeypatch) -> Generator[dict[str, str]]:
    """Signed in, with Code steps running in a real sandbox process."""
    headers, _ = setup(client, [])
    services: ApplicationServices = client.app.state.services  # pyrefly: ignore[missing-attribute]
    with running_sandbox(monkeypatch) as sandbox:
        service = replace(services.code_sandbox, catalog=SandboxCatalog([sandbox]))
        code = SandboxWorkflowCode(service, services.audit.log, 1024 * 1024)
        runs: WorkflowRunService = services.workflow_runs
        queue = InlineRuns()
        queue.worker = replace(runs, queue=queue, steps=replace(runs.steps, code=code))
        client.app.state.services = replace(services, workflow_runs=queue.worker)  # pyrefly: ignore[missing-attribute]
        yield headers


def code_node(key: str, code: str, **settings) -> dict:
    return {**node(key, "code", **{"source": BODY, "code": code, **settings}), "version": 2}


def test_a_run_passes_data_through_code_to_the_next_step(client: TestClient, csrf) -> None:
    nodes = [
        node("start", "start"),
        node("rate", "template", text="3"),
        code_node(
            "price",
            "print('rows', len(data))\nreturn [{'total': r['n'] * int(inputs['rate'])} for r in data]",
            source=ROWS,
            inputs={"rate": "{{rate.text}}"},
        ),
        node("top", "limit", source={"node_key": "price", "port": "out", "path": ["items"]}, limit=1, last=True),
        node("end", "end", outputs=[{"name": "top", "value": "{{top.items.0.json.total}}"}]),
    ]
    edges = [edge("start", "rate"), edge("rate", "price"), edge("price", "top"), edge("top", "end")]

    result = run(client, csrf, workflow(client, csrf, nodes, edges), body={"rows": [{"n": 2}, {"n": 5}]})

    assert result["status"] == "succeeded", result
    steps = by_key(result)
    assert [row["json"] for row in steps["price"]["outputs"]["items"]] == [{"total": 6}, {"total": 15}]
    assert steps["price"]["outputs"]["printed"] == "rows 2\n"
    assert steps["top"]["outputs"]["items"][0]["sources"][0]["index"] == 1
    assert str(result["outputs"]["top"]) == "15"


@pytest.mark.parametrize(
    ("code", "error"),
    [("x = 1\nreturn data[0]['missing']", "sandbox_error"), ("while True: pass", "sandbox_timeout")],
)
def test_a_failure_takes_the_error_branch(client: TestClient, csrf, code, error) -> None:
    limits = {"timeout_seconds": 1, "memory_mb": 64, "output_chars": 1000}
    client.put("/console/api/code-sandbox", json={"provider": "monty", "limits": limits}, headers=csrf)
    nodes = [
        node("start", "start"),
        code_node("work", code, on_error="branch"),
        node("told", "template", text="{{work.error.code}}: {{work.error.message}}"),
        node("end", "end"),
    ]
    edges = [edge("start", "work"), edge("work", "end"), edge("work", "told", "error"), edge("told", "end")]

    result = run(client, csrf, workflow(client, csrf, nodes, edges), body={"n": 2})

    assert result["status"] == "succeeded", result
    text = by_key(result)["told"]["outputs"]["text"]
    assert text.startswith(f"{error}: ")
    if error == "sandbox_error":
        assert "Line 2\n" in text
