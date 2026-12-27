"""Testing one idea: marks, the board, running again, and cases with several inputs (spec EV-06)."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.integration.controllers.test_evaluation import URL
from tests.integration.controllers.test_evaluation_workflows import CHAT, World, flow
from tests.integration.controllers.test_workflow_runs import node

ALONE: dict[str, Any] = {"metrics": [], "judge": None}
THREE = "question\nOne?\nTwo?\nThree?\n"


@pytest.fixture
def world(client: TestClient) -> World:
    return World(client)


def steps(words: str) -> list[dict[str, Any]]:
    """`read` depends on the case, `rate` does not."""
    read = node("read", "template", text="Read {{start.message.text}}")
    return [
        CHAT,
        read,
        node("rate", "template", text=words),
        node("reply", "reply", message="{{rate.text}}: {{read.text}}"),
    ]


def board(world: World, run: str) -> dict[str, Any]:
    response = world.client.get(f"{URL}/runs/{run}/board")
    assert response.status_code == 200, response.text
    return response.json()


def mark(world: World, run: str, answer: str, **body: Any) -> Any:
    return world.client.put(f"{URL}/runs/{run}/answers/{answer}/mark", json=body, headers=world.csrf)


def again(world: World, run: str, **body: Any) -> str:
    response = world.client.post(f"{URL}/runs/{run}/again", json=body, headers=world.csrf)
    assert response.status_code == 201, response.text
    world.finish()
    return response.json()["id"]


def outcomes(found: dict[str, Any]) -> list[tuple[str | None, str | None, str | None]]:
    return [(a["outcome"], a["decided_by"], a["step"]) for a in found["answers"]]


def test_mark_once_and_only_look_at_what_changed(world: World) -> None:
    workflow = world.save(steps("Good"))
    started = world.begin(flow(workflow), questions=THREE, **ALONE)
    assert started.status_code == 201, started.text
    first = started.json()["id"]
    world.finish()

    found = board(world, first)
    assert outcomes(found) == [("review", None, None)] * 3
    assert [s["key"] for s in found["variants"][0]["steps"]] == ["read", "rate", "$answer"]
    ids = [a["id"] for a in found["answers"]]
    seen = world.client.get(f"{URL}/runs/{first}/answers/{ids[0]}").json()
    assert [(p["name"], p["value"]) for p in seen["parts"]][:2] == [("read", "Read One?"), ("rate", "Good")]

    assert mark(world, first, ids[0], good=True).json()["outcome"] == "good"
    assert mark(world, first, ids[1], good=False, step="gone").json()["code"] == "step_not_in_answer"
    assert mark(world, first, ids[1], good=False, step="rate").json()["step"] == "rate"
    assert mark(world, first, str(uuid4()), good=True).json()["code"] == "answer_not_found"
    counted = board(world, first)["variants"][0]
    assert (counted["good"], counted["wrong"], counted["review"]) == (1, 1, 1)
    assert [(s["key"], s["broken"]) for s in counted["steps"]] == [("read", 0), ("rate", 1), ("$answer", 0)]

    # The same workflow again: nobody has to say it twice.
    second = again(world, first)
    found = board(world, second)
    assert outcomes(found) == [("good", "known", None), ("wrong", "known", "rate"), ("review", None, None)]
    since = found["variants"][0]["since_last"]
    assert (since["evaluation_id"], since["better"], since["broke"], since["still_wrong"]) == (first, [], [], [2])

    # A fix changes every answer; a person says which are fine now, and the board says what got better or broke.
    world.save(steps("Better"), workflow)
    third = again(world, second)
    found = board(world, third)
    assert found["variants"][0]["approach"]["version"] == 2
    assert outcomes(found) == [("review", None, None)] * 3
    ids = [a["id"] for a in found["answers"]]
    changed = world.client.get(f"{URL}/runs/{third}/answers/{ids[0]}").json()
    assert [p["good_before"] for p in changed["parts"]] == [None, "Good", "Good: Read One?"]
    mark(world, third, ids[0], good=False)
    mark(world, third, ids[1], good=True)
    since = board(world, third)["variants"][0]["since_last"]
    assert (since["better"], since["broke"], since["still_wrong"]) == ([2], [1], [])
    listed = world.client.get(f"{URL}/runs").json()
    assert listed[0]["outcomes"] == [{"good": 1, "wrong": 1, "review": 1}]


def test_a_mark_counts_for_every_equal_answer_and_goes_with_the_case(world: World) -> None:
    run = world.begin(flow(world.save(steps("Good"))), repeats=3, questions=THREE, **ALONE).json()
    world.finish()
    answers = board(world, run["id"])["answers"]
    mark(world, run["id"], answers[0]["id"], good=True)
    assert outcomes(board(world, run["id"]))[:4] == [
        ("good", "person", None),
        ("good", "known", None),
        ("good", "known", None),
        ("review", None, None),
    ]

    # Another question is another case, so what was said about the old one is forgotten.
    set_url = f"{URL}/question-sets/{run['question_set_id']}"
    case = world.client.get(set_url).json()["items"][0]["id"]
    world.client.patch(f"{set_url}/questions/{case}", json={"question": "One?", "criterion": None}, headers=world.csrf)
    assert outcomes(board(world, again(world, run["id"])))[0][0] == "good"
    world.client.patch(f"{set_url}/questions/{case}", json={"question": "Uno?"}, headers=world.csrf)
    world.client.patch(f"{set_url}/questions/{case}", json={"question": "One?"}, headers=world.csrf)
    assert outcomes(board(world, again(world, run["id"])))[0][0] == "review"
    assert world.client.delete(set_url, headers=world.csrf).status_code == 204
    gone = world.client.post(f"{URL}/runs/{run['id']}/again", json={}, headers=world.csrf)
    assert gone.json()["code"] == "setup_gone"


def test_a_judge_may_call_an_answer_the_same_but_never_wrong(world: World) -> None:
    judged = {"metrics": [], "same_meaning": True}
    assert (
        world.begin(flow(world.save(steps("Good"))), **{**judged, "judge": None}).json()["code"]
        == "judge_not_configured"
    )
    workflow = world.save(steps("Good"))
    first = world.begin(flow(workflow), questions=THREE, **judged).json()["id"]
    world.finish()
    ids = [a["id"] for a in board(world, first)["answers"]]
    mark(world, first, ids[0], good=True)
    mark(world, first, ids[1], good=True)
    asked = len(world.judge.rows)

    world.save(steps("Better."), workflow)
    second = again(world, first)
    rows = world.judge.rows[asked:]
    compared = [row for call in rows for row in (call if isinstance(call, list) else [call]) if row.criterion]
    assert len(compared) == 2
    assert "Good: Read One?" in (compared[0].criterion or "")
    assert {o[0] for o in outcomes(board(world, second))} <= {"good", "review"}


def test_an_agent_is_marked_like_a_workflow(world: World) -> None:
    run = world.begin({}, questions=THREE, **ALONE).json()["id"]
    world.finish()
    found = board(world, run)
    assert [p["key"] for p in found["answers"][0]["parts"]] == ["$answer"]
    mark(world, run, found["answers"][0]["id"], good=True)
    assert outcomes(board(world, again(world, run, first=1))) == [("good", "known", None)]


SCHEMA = {
    "type": "object",
    "properties": {"cv": {"type": "string"}, "years": {"type": "integer"}, "strict": {"type": "boolean"}},
    "required": ["cv", "years"],
}


def hiring() -> list[dict[str, Any]]:
    said = [
        {"name": "said", "value": "{{start.inputs.cv}} needs {{start.inputs.years}} strict {{start.inputs.strict}}"}
    ]
    return [node("start", "start", inputs=SCHEMA), node("end", "end", outputs=said)]


def test_columns_fill_the_fields_of_a_workflow(world: World) -> None:
    workflow = world.save(hiring())
    cases = "cv,years,strict,notes\nAn,3,yes,x\nBinh,many,no,\n"
    uploaded = world.upload(cases, "CVs").json()
    assert uploaded["input_columns"] == ["cv", "years", "strict", "notes"]
    body = {"question_set_id": uploaded["id"], "variants": [flow(workflow)], **ALONE}
    warned = world.client.post(f"{URL}/runs/preview", json=body, headers=world.csrf).json()
    assert warned == [{"code": "column_unused", "variant": 0, "names": ["notes"]}]

    run = world.client.post(f"{URL}/runs", json=body, headers=world.csrf).json()["id"]
    world.finish()
    found = board(world, run)["answers"]
    assert found[0]["question"].startswith("cv: An\nyears: 3")
    assert "An needs 3 strict true" in world.answers(run)[0]["answer"].replace("True", "true")
    # A value that does not fit fails its own case only.
    assert outcomes(board(world, run))[1][:2] == ("wrong", "error")

    missing = world.begin(flow(workflow), questions="cv\nAn\n", **ALONE)
    assert missing.json()["code"] in {"workflow_needs_other_inputs", "question_field_needed"}
    template = world.client.get(f"{URL}/workflows/{workflow}/template", params={"version": 1})
    assert template.status_code == 200
    assert template.content[:2] == b"PK"


def test_old_answers_have_no_board_and_cannot_be_marked(world: World, migrated_engine: Engine) -> None:
    run = world.begin(flow(world.save(steps("Good"))), questions=THREE, **ALONE).json()["id"]
    world.finish()
    with migrated_engine.begin() as conn:
        conn.execute(text("UPDATE evaluation_answers SET facts = '[]', parts = '{}', outcome = NULL"))
    found = board(world, run)
    assert found["variants"][0]["steps"] == []
    assert mark(world, run, found["answers"][0]["id"], good=True).json()["code"] == "answer_not_ready"
    assert UUID(found["answers"][0]["id"])
