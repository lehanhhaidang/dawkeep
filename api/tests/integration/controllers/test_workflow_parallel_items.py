"""Several items of a For-each at the same time (spec W14): real PostgreSQL, threads, and scripted models."""

import threading
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from adapters.workflows.steps import ChatWorkflowModels
from enums.providers import ProviderErrorKind
from extensions.application_services import ApplicationServices
from services.chat.contracts import ChatModelError, ModelRequest, ModelResult, TextChunk
from services.chat.events import Usage
from services.workflows.run_contracts import WorkflowRunId
from tests.integration.controllers import test_workflow_runs, test_workflow_waiting
from tests.integration.controllers.test_workflow_runs import MODEL, by_key, edge, node, run, workflow

WAIT = 20.0
"""Seconds before a test gives up on items that should meet."""


class Together:
    """Answers in capitals, each group of `size` only once all of them have asked, and the last one first."""

    def __init__(self, size: int, refuse: str = "") -> None:
        self.meet = threading.Barrier(size)
        self.refuse = refuse
        self.asked: list[str] = []
        self.answered: list[str] = []
        self.turn = threading.Condition()

    def run(self, request: ModelRequest, sink: Callable[[Any], bool]) -> ModelResult:
        text = request.question
        with self.turn:
            self.asked.append(text)
        self.meet.wait(WAIT)
        with self.turn:
            group = sorted(self.asked, reverse=True)
            self.turn.wait_for(lambda: len(self.answered) == group.index(text), WAIT)
            self.answered.append(text)
            self.turn.notify_all()
        if text == self.refuse:
            raise ChatModelError(ProviderErrorKind.INVALID_REQUEST)
        sink(TextChunk(text=text.upper()))
        return ModelResult(usage=Usage(input_tokens=1, output_tokens=1), completed=True)


def use(client: TestClient, runner: Any) -> dict[str, str]:
    csrf, _ = test_workflow_runs.setup(client, ["unused"])
    services: ApplicationServices = client.app.state.services  # pyrefly: ignore[missing-attribute]
    worker = services.workflow_runs
    models = ChatWorkflowModels(runner, services.chat_runs.credentials)
    changed = replace(worker, steps=replace(worker.steps, models=models))
    changed.queue.worker = changed  # pyrefly: ignore[missing-attribute]
    client.app.state.services = replace(services, workflow_runs=changed)  # pyrefly: ignore[missing-attribute]
    return csrf


def each(items: str, inner: dict, **settings: Any) -> tuple[list[dict], list[dict]]:
    nodes = [
        node("start", "start"),
        node("list", "template", text=items),
        {**node("each", "for_each", list="{{list.text}}", **settings), "version": 2},
        {**inner, "parent": "each"},
        node("end", "end"),
    ]
    return nodes, [edge("start", "list"), edge("list", "each"), edge("each", "end")]


ASK = node("say", "llm", model=MODEL, message="{{item}}")


def test_items_work_side_by_side_and_results_keep_the_order_of_the_list(client: TestClient) -> None:
    models = Together(3)
    csrf = use(client, models)

    found = run(client, csrf, workflow(client, csrf, *each('["a", "b", "c"]', ASK, parallel=3)))

    assert found["status"] == "succeeded", found
    assert models.answered == ["c", "b", "a"]
    outputs = by_key(found)["each"]["outputs"]
    assert outputs["results"] == ["A", "B", "C"]
    assert [item["index"] for item in outputs["items"]] == [0, 1, 2]


@pytest.mark.parametrize(
    ("on_failure", "status", "results"),
    [("skip", "succeeded", ["A", "C"]), ("empty", "succeeded", ["A", None, "C"]), ("stop", "failed", None)],
)
def test_a_failing_item_beside_others(
    client: TestClient, on_failure: str, status: str, results: list[str | None] | None
) -> None:
    csrf = use(client, Together(3, refuse="b"))

    found = run(client, csrf, workflow(client, csrf, *each('["a", "b", "c"]', ASK, parallel=3, on_failure=on_failure)))

    assert found["status"] == status, found
    outputs = by_key(found)["each"]["outputs"]
    assert outputs.get("results") == results
    assert [item["status"] for item in outputs["items"]] == ["succeeded", "failed", "succeeded"]


def test_no_new_item_begins_after_a_failure_that_stops_the_run(client: TestClient) -> None:
    models = Together(2, refuse="b")
    csrf = use(client, models)

    found = run(client, csrf, workflow(client, csrf, *each('["a", "b", "c", "d"]', ASK, parallel=2)))

    assert found["status"] == "failed"
    assert set(models.asked) == {"a", "b"}


def test_items_that_wait_for_people_keep_their_places_and_go_on_in_any_order(client: TestClient) -> None:
    csrf = test_workflow_waiting.setup(client)
    question = node("ok", "ask", kind="approval", message="{{item}}?")
    nodes, edges = each('["a", "b", "c"]', question, parallel=2, output="{{item}}")
    run_id = test_workflow_waiting.run_of(client, csrf, nodes, edges)

    def open_questions() -> dict[str, str]:
        return {r["message"]: r["id"] for r in client.get(test_workflow_waiting.REQUESTS).json()}

    def approve(message: str) -> None:
        path = f"{test_workflow_waiting.REQUESTS}/{open_questions()[message]}"
        answered = client.post(path, json={"action": "accept"}, headers=csrf)
        assert answered.status_code < 300, answered.text

    assert test_workflow_waiting.result(client, run_id)["status"] == "waiting"
    assert set(open_questions()) == {"a?", "b?"}
    approve("b?")
    assert set(open_questions()) == {"a?", "c?"}
    approve("c?")
    approve("a?")

    found = test_workflow_waiting.result(client, run_id)
    assert found["status"] == "succeeded", found
    assert by_key(found)["each"]["outputs"]["results"] == ["a", "b", "c"]


def test_another_worker_goes_on_with_every_open_item(client: TestClient) -> None:
    class Dies(Together):
        dead = False

        def run(self, request: ModelRequest, sink: Callable[[Any], bool]) -> ModelResult:
            if self.dead:
                return super().run(request, sink)
            self.meet.wait(WAIT)
            if request.question == "a":
                sink(TextChunk(text="A"))
                return ModelResult(usage=Usage(), completed=True)
            raise MemoryError

    models = Dies(3)
    csrf = use(client, models)
    services: ApplicationServices = client.app.state.services  # pyrefly: ignore[missing-attribute]
    key = workflow(client, csrf, *each('["a", "b", "c"]', ASK, parallel=3))
    with pytest.raises(MemoryError):
        run(client, csrf, key)
    run_id = client.get(f"{test_workflow_runs.BASE}/{key}/runs").json()[0]["id"]

    models.dead, models.meet = True, threading.Barrier(2)
    services.workflow_runs.advance(WorkflowRunId(run_id))

    found = client.get(f"{test_workflow_runs.BASE}/runs/{run_id}").json()
    assert found["status"] == "succeeded", found
    assert by_key(found)["each"]["outputs"]["results"] == ["A", "B", "C"]
    assert sorted(models.asked) == ["b", "c"]
