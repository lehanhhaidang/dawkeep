"""LLM and Agent steps look at a file of the workflow: real PostgreSQL and files, a recording model (spec VI-01)."""

import json
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from adapters.workflows.steps import ChatWorkflowModels
from tests.integration.controllers.test_chat_images import PNG
from tests.integration.controllers.test_workflow_runs import Answers
from tests.integration.controllers.test_workflow_waiting import MODEL, by_key, edge, node, result, run_of, setup

FILES = "/console/api/workflow-resources/files"


def looking(client: TestClient, look: dict, data: bytes = PNG, **agent: Any) -> tuple[dict, Answers]:
    """Runs a workflow whose `look` step sees an uploaded file, named by an earlier step."""
    csrf = setup(client)
    file = client.post(FILES, files={"file": ("chart.png", data)}, headers=csrf).json()
    model = Answers([json.dumps({"file_id": file["file_id"]}), "A chart."])
    services: Any = client.app.state.services  # pyrefly: ignore[missing-attribute]
    runs = services.workflow_runs
    runs.steps.agents.queue.worker = replace(services.chat_runs, model=model)
    runs.queue.worker = replace(
        runs, steps=replace(runs.steps, models=ChatWorkflowModels(model, services.chat_runs.credentials))
    )
    services.chat_runs.runs._ended.target = runs.queue.worker.continue_after
    client.app.state.services = replace(services, workflow_runs=runs.queue.worker)  # pyrefly: ignore[missing-attribute]
    if agent:
        app = client.post("/console/api/apps", json={"name": "Eyes", "model": MODEL, **agent}, headers=csrf).json()
        prompt = f"/console/api/apps/{app['id']}/prompt"
        client.put(f"{prompt}/draft", json={"content": "Look."}, headers=csrf)
        client.post(f"{prompt}/publish", headers=csrf)
        look["settings"]["agent_id"] = app["id"]
    nodes = [
        node("start", "start"),
        node("pick", "llm", model=MODEL, message="Which file?", json=True),
        look,
        node("end", "end"),
    ]
    run_id = run_of(client, csrf, nodes, [edge("start", "pick"), edge("pick", "look"), edge("look", "end")])
    return result(client, run_id), model


SEES = {"message": "What is it?", "images": "{{pick.json}}"}


@pytest.mark.parametrize(
    ("kind", "settings", "agent"),
    [
        ("llm", {"model": MODEL}, {}),
        ("agent", {"mode": "define", "model": MODEL, "instructions": "Look."}, {}),
        ("agent", {"mode": "use"}, {"images": {"enabled": True}}),
    ],
)
def test_a_step_shows_the_model_a_file(client: TestClient, kind: str, settings: dict, agent: dict) -> None:
    done, model = looking(client, node("look", kind, **SEES, **settings), **agent)

    assert done["status"] == "succeeded", done
    asked = model.requests[1]
    assert (asked.question, [(i.media_type, i.data) for i in asked.images]) == ("What is it?", [("image/png", PNG)])


def test_an_agent_with_images_turned_off_fails_the_step(client: TestClient) -> None:
    done, model = looking(client, node("look", "agent", **SEES, mode="use"), images={"enabled": False})
    assert by_key(done)["look"]["error_code"] == "agent_images_off"
    assert len(model.requests) == 1


def test_a_file_that_is_no_image_fails_the_step(client: TestClient) -> None:
    done, model = looking(client, node("look", "llm", **SEES, model=MODEL), data=b"plain text")
    assert by_key(done)["look"]["error_code"] == "image_unsupported"
    assert len(model.requests) == 1
