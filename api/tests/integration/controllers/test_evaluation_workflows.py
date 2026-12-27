"""Agents and workflows in one evaluation (spec EV-01): real PostgreSQL and Redis, fake agent and judge.

Workflow runs wait in `runs_queue` until the test moves them, as they do in another Celery task.
"""

from dataclasses import replace
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import Engine, text

from services.evaluation.worker import EvaluationWorker, Progress
from services.workflows.run_contracts import Passage, WorkflowRunId
from tests.integration.controllers import test_evaluation
from tests.integration.controllers.test_evaluation import URL
from tests.integration.controllers.test_workflow_chats import Held
from tests.integration.controllers.test_workflow_runs import BASE, edge, node

CHAT = node("start", "start", chat={})
TWO = "question,expected_answer\nOne?,1\nTwo?,2\n"


def replying(words: str) -> list[dict[str, Any]]:
    return [CHAT, node("reply", "reply", message=words + " {{start.message.text}}")]


class World(test_evaluation.World):
    def __init__(self, client: TestClient) -> None:
        super().__init__(client)
        self.runs_queue = Held()
        services = client.app.state.services  # pyrefly: ignore[missing-attribute]
        self.engine = replace(services.workflow_runs, queue=self.runs_queue)
        trials = replace(services.evaluation_runs.workflows, runs=self.engine)
        self.worker: EvaluationWorker = replace(self.worker, workflows=trials)
        client.app.state.services = replace(  # pyrefly: ignore[missing-attribute]
            services,
            workflow_runs=self.engine,
            evaluation_worker=self.worker,
            evaluation_runs=replace(services.evaluation_runs, workflows=trials),
        )

    def save(self, nodes: list[dict[str, Any]], workflow_id: str | None = None, *, publish: bool = True) -> str:
        if workflow_id is None:
            created = self.client.post(BASE, json={"name": f"Flow {uuid4().hex[:6]}"}, headers=self.csrf)
            workflow_id = created.json()["id"]
        edges = [edge(a["key"], z["key"]) for a, z in zip(nodes, nodes[1:], strict=False)]
        path = f"{BASE}/{workflow_id}"
        body = {"graph": {"version": 1, "nodes": nodes, "edges": edges}}
        assert self.client.put(f"{path}/draft", json=body, headers=self.csrf).status_code == 200
        if publish:
            published = self.client.post(f"{path}/publish", json={}, headers=self.csrf)
            assert published.status_code == 201, published.text
        assert workflow_id is not None
        return workflow_id

    def begin(self, *variants: dict[str, Any], questions: str = TWO, **changes: Any) -> Any:
        name = f"Set {uuid4().hex[:6]}"
        return self.start(self.upload(questions, name).json()["id"], variants=list(variants), **changes)

    def step(self) -> Progress:
        """One task of the evaluation."""
        ids = self.queue.queued.pop(0)
        progress = self.worker.advance(*ids)
        if progress in {Progress.MORE, Progress.WAITING}:
            self.queue.enqueue(*ids)
        return progress

    def move(self) -> int:
        """The tasks of the workflow runs."""
        taken = self.runs_queue.take()
        for run_id in taken:
            assert self.engine.advance(WorkflowRunId(run_id))
        return len(taken)

    def finish(self) -> None:
        for _ in range(50):
            if not self.queue.queued:
                return
            self.step()
            self.move()
        pytest.fail("the evaluation does not end")

    def answers(self, run_id: str, variant: int = 0) -> list[dict[str, Any]]:
        rows = self.client.get(f"{URL}/runs/{run_id}/rows").json()
        return [row["answers"][variant] for row in rows]


def flow(workflow_id: str, version: int | None = 1, **changes: Any) -> dict[str, Any]:
    return {"kind": "workflow", "workflow_id": workflow_id, "version": version, **changes}


@pytest.fixture
def world(client: TestClient) -> World:
    return World(client)


def test_an_agent_and_a_workflow_answer_the_same_questions(world: World, migrated_engine: Engine) -> None:
    """Example 1."""
    workflow = world.save(replying("Better."))
    started = world.begin({}, flow(workflow), metrics=["answer_correctness"], embedding=None, criteria=["Better."])
    assert started.json().get("code") == "embedding_required"
    started = world.begin({}, flow(workflow), metrics=[], criteria=["Better."])
    assert started.status_code == 201, started.text
    run = started.json()
    assert [(a["kind"], a["name"], a["version"]) for a in run["approaches"]] == [
        ("agent", world.app["name"], None),
        ("workflow", run["approaches"][1]["name"], 1),
    ]

    world.finish()

    detail = world.detail(run["id"])
    assert (detail["status"], detail["done"], detail["failed"]) == ("completed", 4, 0)
    assert [a["answer"] for a in world.answers(run["id"], 1)] == ["Better. One?", "Better. Two?"]
    assert [(c["variant"], c["better"], c["worse"]) for c in detail["criteria_comparison"]] == [(1, 2, 0)]
    answer = world.answers(run["id"], 1)[0]
    history = world.client.get(f"{BASE}/{workflow}/runs").json()
    assert answer["workflow_run_id"] in [entry["id"] for entry in history]
    assert {entry["trigger"] for entry in history} == {"evaluation"}
    assert world.client.get(BASE).json()[0]["last_run"] is None

    cells = world.client.get(f"{URL}/runs/{run['id']}/result")
    rows = list(load_workbook(BytesIO(cells.content)).worksheets[0].iter_rows(values_only=True))
    at = rows[0].index("approach")
    used = ("input_tokens", "output_tokens", "latency_ms")
    decided = ("outcome", "decided_by", "went_wrong_at", "outcome_reason")
    assert rows[0][at:] == ("approach", "kind", "version", *used, *decided)
    assert rows[2][at + 1 : at + 3] == ("workflow", "1")

    assert world.client.delete(f"{URL}/runs/{run['id']}", headers=world.csrf).status_code == 204
    with migrated_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM workflow_runs")).scalar_one() == 0


def test_a_version_and_the_draft_stay_as_they_were_at_the_start(world: World) -> None:
    """Example 2."""
    workflow = world.save(replying("First"))
    world.save(replying("Draft"), workflow, publish=False)
    run = world.begin(flow(workflow), flow(workflow, None)).json()
    world.save(replying("Later"), workflow)

    world.finish()

    assert [world.answers(run["id"], v)[0]["answer"] for v in (0, 1)] == ["First One?", "Draft One?"]
    assert [a["version"] for a in run["approaches"]] == [1, None]


def test_no_worker_waits_for_a_workflow(world: World) -> None:
    world.begin(flow(world.save(replying("Hi"))))

    assert world.step() is Progress.WAITING
    assert len(world.runs_queue.ids) == 2
    assert world.step() is Progress.WAITING
    world.move()
    assert [world.step(), world.step()] == [Progress.MORE, Progress.DONE]


def test_a_field_takes_the_question(world: World) -> None:
    schema = {"type": "object", "properties": {"ask": {"type": "string"}, "note": {"type": "string"}}}
    end = node("end", "end", outputs=[{"name": "said", "value": "Heard {{start.inputs.ask}}"}])
    workflow = world.save([node("start", "start", inputs=schema), end])

    assert world.begin(flow(workflow)).json()["code"] == "question_field_needed"
    assert world.begin(flow(workflow, question_field="size")).json()["code"] == "question_field_needed"
    run = world.begin(flow(workflow, question_field="ask")).json()
    world.finish()
    assert world.answers(run["id"])[0]["answer"] == "Heard One?"


def test_workflows_that_cannot_be_asked_are_refused(world: World) -> None:
    """Examples 4 and 5."""
    end = node("end", "end", outputs=[{"name": "said", "value": "Hi"}])
    post = node("post", "http_request", method="POST", url="https://example.com")
    ask = node("ask", "ask", kind="confirm", message="Go?", wait_hours=1)
    schema = {
        "type": "object",
        "properties": {"ask": {"type": "string"}, "size": {"type": "integer"}},
        "required": ["ask", "size"],
    }

    silent = world.begin(flow(world.save([node("start", "start"), end])))
    other = world.begin(flow(world.save([node("start", "start", inputs=schema), end])))
    writes = world.begin({}, flow(writer := world.save([CHAT, post, end])))
    waits = world.begin(flow(world.save([CHAT, ask, end])), confirm_actions=True)
    gone = world.begin(flow(str(UUID(int=1))))
    version = world.begin(flow(writer, 9))

    found = [(r.status_code, r.json()["code"]) for r in (silent, other, writes, waits, gone, version)]
    assert found == [
        (422, "workflow_takes_no_question"),
        (422, "workflow_needs_other_inputs"),
        (422, "confirmation_required"),
        (422, "workflow_waits_for_person"),
        (404, "workflow_not_found"),
        (404, "workflow_version_not_found"),
    ]
    assert writes.json()["steps"][0].endswith("post")
    assert (world.queue.queued, world.runs_queue.ids) == ([], [])
    assert world.begin(flow(writer), confirm_actions=True).status_code == 201

    facts = world.client.get(f"{URL}/workflows/{writer}").json()
    assert (facts["takes_chat"], facts["writes"], facts["waits"]) == (True, ["post"], [])


def test_the_same_approach_twice_is_refused(world: World) -> None:
    workflow = world.save(replying("Hi"))
    assert world.begin(flow(workflow), flow(workflow)).json()["code"] == "invalid_evaluation"
    assert world.begin(*[{"prompt": f"P{n}"} for n in range(5)]).status_code == 422


def test_a_failed_run_is_asked_again_with_a_new_one(world: World) -> None:
    """Example 6."""
    stop = node("stop", "stop_error", code="too_hard", message="No.")
    gate = node(
        "gate",
        "condition",
        match="all",
        rules=[{"left": "{{start.message.text}}", "operator": "equals", "right": "Two?"}],
    )
    reply = node("reply", "reply", message="Fine")
    created = world.client.post(BASE, json={"name": "Picky"}, headers=world.csrf).json()["id"]
    edges = [edge("start", "gate"), edge("gate", "stop", "true"), edge("gate", "reply", "false")]
    body = {"graph": {"version": 1, "nodes": [CHAT, gate, stop, reply], "edges": edges}}
    world.client.put(f"{BASE}/{created}/draft", json=body, headers=world.csrf)
    run = world.begin(flow(created, None)).json()
    world.finish()

    detail = world.detail(run["id"])
    assert (detail["status"], detail["done"], detail["failed"]) == ("completed", 1, 1)
    before = world.answers(run["id"])[1]
    assert before["error_code"] == "too_hard"

    world.post(f"{run['id']}/resume")
    world.finish()
    again = world.answers(run["id"])[1]
    assert again["error_code"] == "too_hard"
    assert again["workflow_run_id"] != before["workflow_run_id"]


def test_a_run_that_takes_too_long_is_stopped(world: World) -> None:
    """Example 7."""
    workflow = world.save(replying("Hi"))
    run = world.begin(flow(workflow)).json()
    world.step()
    world.worker = replace(world.worker, workflow_timeout=timedelta(seconds=-1))
    world.step()

    assert [a["error_code"] for a in world.answers(run["id"])] == ["answer_timed_out"] * 2
    statuses = {entry["status"] for entry in world.client.get(f"{BASE}/{workflow}/runs").json()}
    assert statuses == {"stopped"}


def test_stopping_the_evaluation_stops_its_runs_and_it_can_go_on(world: World) -> None:
    """Example 8."""
    workflow = world.save(replying("Hi"))
    run = world.begin(flow(workflow)).json()
    world.step()

    cancelled = world.post(f"{run['id']}/cancel").json()
    assert (cancelled["status"], cancelled["done"], cancelled["failed"]) == ("cancelled", 0, 0)
    assert {a["status"] for a in world.answers(run["id"])} == {"pending"}
    assert {entry["status"] for entry in world.client.get(f"{BASE}/{workflow}/runs").json()} == {"stopped"}
    assert world.step() is Progress.DONE

    world.post(f"{run['id']}/resume")
    world.finish()
    assert world.detail(run["id"])["done"] == 2


def test_an_evaluation_stopped_while_runs_begin_leaves_none_behind(world: World) -> None:
    workflow = world.save(replying("Hi"))
    run = world.begin(flow(workflow)).json()
    trials: Any = world.worker.workflows

    def begin(*args: Any) -> bool:
        world.post(f"{run['id']}/cancel")
        return trials.begin(*args)

    meanwhile: Any = SimpleNamespace(result=trials.result, stop=trials.stop, begin=begin)
    world.worker = replace(world.worker, workflows=meanwhile)
    world.step()

    assert {entry["status"] for entry in world.client.get(f"{BASE}/{workflow}/runs").json()} == {"stopped"}


def test_a_worker_that_died_before_starting_the_runs(world: World) -> None:
    """Example 9."""
    run = world.begin(flow(world.save(replying("Hi")))).json()
    ids = world.queue.queued[0]
    claimed = world.worker.store.claim(*ids, 2)

    world.finish()

    answers = world.answers(run["id"])
    assert [a["answer"] for a in answers] == ["Hi One?", "Hi Two?"]
    assert {a["workflow_run_id"] for a in answers} == {str(item.workflow_run_id) for item in claimed}


def test_a_deleted_workflow_fails_only_its_own_answers(world: World) -> None:
    """Example 10."""
    workflow = world.save(replying("Hi"))
    run = world.begin({}, flow(workflow)).json()
    assert world.client.delete(f"{BASE}/{workflow}", headers=world.csrf).status_code == 204

    world.finish()

    detail = world.detail(run["id"])
    assert (detail["status"], detail["done"], detail["failed"]) == ("completed", 2, 2)
    assert {a["error_code"] for a in world.answers(run["id"], 1)} == {"workflow_deleted"}


def test_a_full_workflow_queue_only_makes_the_questions_wait(world: World) -> None:
    run = world.begin(flow(world.save(replying("Hi")))).json()
    trials: Any = world.worker.workflows
    limits = replace(world.engine.steps.limits, max_queued=1)
    crowded = replace(world.engine, steps=replace(world.engine.steps, limits=limits))
    world.worker = replace(world.worker, workflows=replace(trials, runs=crowded))

    assert world.step() is Progress.WAITING
    assert len(world.runs_queue.ids) == 1
    world.move()
    world.finish()
    assert world.detail(run["id"])["done"] == 2


def test_what_the_variants_read_is_recorded(world: World) -> None:
    base = {"name": "Law", "description": "", "retrieval": {}}
    created = world.client.post("/console/api/knowledge-bases", json=base, headers=world.csrf)
    assert created.status_code == 201, created.text
    find = node("find", "knowledge", knowledge_base_ids=[created.json()["id"]], query="{{start.message.text}}")
    world.begin({}, flow(world.save([CHAT, find, node("reply", "reply", message="Hi")])))
    ids = world.queue.queued[0]

    agent = world.worker.store.snapshot(*ids, 0)["agent"]
    recorded = world.worker.store.snapshot(*ids, 1)

    assert (agent["name"], agent["knowledge_bases"]) == (world.app["name"], [])
    assert [n["key"] for n in recorded["graph"]["nodes"]] == ["start", "find", "reply"]
    [law] = recorded["knowledge_bases"]
    assert (law["name"], law["ready_documents"], law["external"]) == ("Law", 0, False)
    assert {"chunk_mode", "chunk_settings", "splitter_version", "embedding_model"} <= law.keys()


CHECKED = (
    "question,expected_answer,must_contain,expected_label\n"
    "One?,Hi One?,hi; one,law\n"
    "Two?,Hello,bye,contract\n"
    "Three?,,,\n"
)


def test_checks_alone_need_no_judge(world: World) -> None:
    """Examples 1 to 3 and 6."""
    kind = node("kind", "template", text="law")
    workflow = world.save([CHAT, kind, node("reply", "reply", message="Hi {{start.message.text}}")])
    checks = [
        {"kind": "must_contain"},
        {"kind": "equals_expected"},
        {"kind": "step_gives", "step": "kind", "path": "text"},
        {"kind": "max_seconds", "number": 60},
    ]
    alone = {"metrics": [], "judge": None, "questions": CHECKED}

    refused = world.begin(flow(workflow), checks=[*checks[:2], {**checks[2], "step": "gone"}], **alone)
    assert refused.json()["code"] == "invalid_evaluation"
    empty = world.begin(flow(workflow), checks=[{"kind": "found_documents"}], **alone)
    assert empty.json()["code"] == "missing_expectations"
    started = world.begin(flow(workflow), {}, checks=checks, **alone)
    assert started.status_code == 201, started.text
    run = started.json()
    world.finish()

    detail = world.detail(run["id"])
    assert (detail["status"], detail["judge_requests"], world.judge.rows) == ("completed", 0, [])
    counts = [[(c["passed"], c["judged"]) for c in v["checks"]] for v in detail["variants"]]
    assert counts == [[(1, 2), (1, 2), (1, 2), (3, 3)], [(0, 2), (0, 2), (0, 0), (3, 3)]]
    assert detail["failed_criteria"] == 2
    assert [c["certainty"]["clear"] for c in detail["checks_comparison"]] == [False] * 4
    second = world.answers(run["id"])[1]
    assert [(c["check"], c["passed"], c["detail"]) for c in second["checks"]][:3] == [
        (0, False, "bye"),
        (1, False, ""),
        (2, False, "law"),
    ]
    rows = world.client.get(f"{URL}/runs/{run['id']}/rows", params={"failed_criteria": True}).json()
    assert [row["position"] for row in rows] == [1, 2]

    cells = world.client.get(f"{URL}/runs/{run['id']}/result")
    header, first, *_ = load_workbook(BytesIO(cells.content)).worksheets[0].iter_rows(values_only=True)
    assert first[header.index("must_contain")] == "pass"
    assert first[header.index("step_gives kind.text (detail)")] == "law"


def test_every_question_can_be_asked_several_times(world: World) -> None:
    """Example 8."""
    workflow = world.save(replying("Hi"))
    assert world.begin(flow(workflow), repeats=2).json()["code"] == "invalid_evaluation"
    run = world.begin(flow(workflow), {}, repeats=3, criteria=["Hi"]).json()
    assert run["answers"] == 12
    world.finish()

    detail = world.detail(run["id"])
    assert (detail["done"], detail["repeats"]) == (12, 3)
    assert detail["variants"][0]["verdicts"][0] == {"criterion": 0, "passed": 6, "judged": 6, "steady": 1.0}
    assert detail["variants"][0]["means"][0]["spread"] == 0
    [row, _] = world.client.get(f"{URL}/runs/{run['id']}/rows").json()
    assert [(a["variant"], a["repeat"]) for a in row["answers"]] == [(v, r) for v in (0, 1) for r in (1, 2, 3)]


def test_a_search_is_tested_without_an_answer(world: World) -> None:
    """Example 5, with a base that only knows keywords, so nothing is embedded."""
    base = {"name": "Law", "description": "", "retrieval": {}}
    kb = world.client.post("/console/api/knowledge-bases", json=base, headers=world.csrf).json()["id"]
    search = {"kind": "knowledge", "knowledge_base_ids": [kb], "top_k": 3}
    library = SimpleNamespace(search=lambda _, wanted: [Passage("Law.pdf", f"About {wanted.query}", 0.9)])
    searches = replace(world.worker.searches, knowledge=library)
    world.worker = replace(world.worker, searches=searches)
    questions = "question,expected_documents\nOne?,law\nTwo?,Contract\n"

    gone = {**search, "knowledge_base_ids": [str(UUID(int=1))]}
    assert world.begin(gone, questions=questions).json()["code"] == "invalid_evaluation"
    started = world.begin(
        search,
        questions=questions,
        checks=[{"kind": "found_documents"}],
        criteria=["Polite."],
        metrics=["faithfulness", "context_relevance"],
    )
    assert started.status_code == 201, started.text
    run = started.json()
    assert [(a["kind"], a["name"], a["top_k"]) for a in run["approaches"]] == [("knowledge", "Law", 3)]
    world.finish()

    assert world.agent.requests == []
    detail = world.detail(run["id"])
    [variant] = detail["variants"]
    assert [(m["metric"], m["scored"]) for m in variant["means"]] == [("faithfulness", 0), ("context_relevance", 2)]
    assert [(c["passed"], c["judged"]) for c in variant["checks"]] == [(1, 2)]
    assert variant["verdicts"] == [{"criterion": 0, "passed": 0, "judged": 0, "steady": None}]
    first = world.answers(run["id"])[0]
    assert (first["contexts"], first["documents"]) == (["About One?"], ["Law.pdf"])
    assert first["problems"] == [{"metric": "faithfulness", "problem": "no_answer"}]


def test_an_approach_is_handed_over(world: World, migrated_engine: Engine) -> None:
    """Spec EX-01."""
    base = {"name": "Law", "description": "", "retrieval": {}}
    kb = world.client.post("/console/api/knowledge-bases", json=base, headers=world.csrf).json()["id"]
    find = node("find", "knowledge", knowledge_base_ids=[kb], query="{{start.message.text}}")
    workflow = world.save([CHAT, find, node("reply", "reply", message="Hi")])
    run = world.begin({}, flow(workflow), questions=CHECKED, criteria=["Polite."]).json()
    path = f"{URL}/runs/{run['id']}/handoff"

    def ask(address: str = path, **body: Any) -> Any:
        return world.client.post(address, json={"variant": 1, **body}, headers=world.csrf)

    assert ask().json()["code"] == "evaluation_active"
    world.finish()
    calls = (len(world.agent.requests), len(world.judge.rows))

    files = {item["path"]: item["content"] for item in ask(problem="Answer law questions.").json()}
    assert set(files) == {"README.md", "FLOW.md", "BEHAVIOR.md", "EVIDENCE.md", "BUILD.md", "config.json"}
    assert "Answer law questions." in files["README.md"]
    assert "Not given" in files["BUILD.md"]
    assert '"Law"' in files["FLOW.md"]
    assert "k = 60" in files["BEHAVIOR.md"]
    assert "B, Criterion: Polite.: better on 0, worse on 0, same on 3 questions\n" in files["EVIDENCE.md"]
    assert "`context_relevance`: " in files["EVIDENCE.md"]
    assert "at least 0 of" not in files["BUILD.md"]
    assert kb not in "".join(files.values())

    agent = {item["path"] for item in ask(variant=0, with_questions=True).json()}
    assert {"prompts/agent.md", "questions.csv"} <= agent
    packed = ZipFile(BytesIO(ask(f"{path}/archive", with_questions=True).content))
    assert set(packed.namelist()) == {*files, "questions.csv"}
    again = world.upload(packed.read("questions.csv").decode(), "Again")
    assert again.status_code == 201, again.text
    assert (len(world.agent.requests), len(world.judge.rows)) == calls

    assert ask(variant=2).json()["code"] == "invalid_evaluation"
    with migrated_engine.begin() as conn:
        conn.execute(text("UPDATE evaluation_runs SET snapshots = '[]'"))
    assert ask().json()["code"] == "handoff_unavailable"
