"""What an evaluation learns from a workflow, before and after a run (spec EV-01)."""

from collections.abc import Mapping, Sequence
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from enums.workflows import RunTrigger
from models import Workflow
from services.evaluation.run_contracts import AnswerId, AnswerRunMissingError, ClaimedAnswer, WorkflowVariant
from services.workflows.contracts import InvalidWorkflowError
from services.workflows.evaluation import WorkflowTrials
from services.workflows.run_contracts import ModelAnswer, Passage, WorkflowRunId
from tests.unit.services.workflows.support import Bench, bench, chain, node

CHAT = node("start", "start", chat={})
MODEL = {"provider": "p", "model": "m"}


class EchoModels:
    def complete(
        self, workspace_id: Any, model: Mapping[str, str], instructions: str, message: str, images: Any = ()
    ) -> ModelAnswer:
        del workspace_id, model, instructions
        return ModelAnswer(message.upper(), 3, 2)


class Library:
    """Every base holds one passage about the question, and one they all share."""

    def search(self, workspace_id: Any, request: Any) -> list[Passage]:
        del workspace_id
        return [Passage("Law", f"About {request.query}", 0.9), Passage("Law", "Shared", 0.5)]


type Graph = tuple[Sequence[dict[str, Any]], Sequence[dict[str, Any]]]


class Lab:
    def __init__(self) -> None:
        self.bench: Bench = bench(models=EchoModels())
        steps = self.bench.service.steps
        object.__setattr__(steps, "knowledge", Library())
        self.stored: dict[tuple[UUID, int | None], dict[str, Any]] = {}
        store = SimpleNamespace(
            get=lambda _, key: SimpleNamespace(
                draft=self.stored.get((key, None)),
                summary=SimpleNamespace(name="Child" if key != self.id else "Law bot"),
            ),
            version=lambda _, key, version: SimpleNamespace(graph=self.stored[key, version]),
            error_handlers=lambda *_: pytest.fail("an evaluation told an error workflow"),
        )
        object.__setattr__(self.bench.service, "workflows", store)
        self.chats: dict[UUID, Any] = {}
        self.trials = WorkflowTrials(
            cast(Any, store), self.bench.service, cast(Any, SimpleNamespace(load=self.chats.get))
        )

    @property
    def id(self) -> UUID:
        return self.bench.workflow_id

    def draft(self, graph: Graph, key: UUID | None = None, version: int | None = None) -> None:
        self.stored[key or self.id, version] = {"version": 1, "nodes": list(graph[0]), "edges": list(graph[1])}

    def another_workflow(self) -> UUID:
        with self.bench.sessions.begin() as session:
            row = Workflow(workspace_id=self.bench.workspace_id, name="Child")
            session.add(row)
            session.flush()
            return row.id

    def begin(self, graph: Graph, question: str = "Is it legal?", field: str | None = None) -> UUID:
        self.draft(graph)
        copy = self.trials.copy(self.bench.workspace_id, self.bench.workflow_id, None)
        variant = WorkflowVariant(self.bench.workflow_id, "Law bot", None, field)
        item = ClaimedAnswer(AnswerId(uuid4()), 0, question, None, workflow_run_id=uuid4())
        assert item.workflow_run_id is not None
        assert self.trials.begin(self.bench.workspace_id, variant, copy.graph, item)
        assert self.trials.begin(self.bench.workspace_id, variant, copy.graph, item)
        return item.workflow_run_id

    def ask(self, graph: Graph, question: str = "Is it legal?", field: str | None = None) -> Any:
        run_id = self.begin(graph, question, field)
        assert self.trials.result(self.bench.workspace_id, run_id) is None
        while self.bench.queue.sent:
            self.bench.service.advance(self.bench.queue.sent.pop(0))
        return self.trials.result(self.bench.workspace_id, run_id)

    def facts(self, graph: Graph) -> Any:
        self.draft(graph)
        return self.trials.copy(self.bench.workspace_id, self.bench.workflow_id, None).facts


@pytest.fixture
def lab() -> Lab:
    return Lab()


def test_a_chat_workflow_answers_with_what_its_replies_say(lab: Lab) -> None:
    result = lab.ask(
        chain(
            CHAT,
            node("find", "knowledge", knowledge_base_ids=[str(uuid4())], query="{{start.message.text}}"),
            node("write", "llm", model=MODEL, message="{{start.message.text}}"),
            node("reply", "reply", message="{{write.text}}"),
            node("more", "reply", message="Ask a lawyer."),
            node("end", "end", outputs=[{"name": "said", "value": "Not this"}]),
        )
    )

    assert (result.answer, result.error_code) == ("IS IT LEGAL?\n\nAsk a lawyer.", None)
    assert result.contexts == ("About Is it legal?", "Shared")
    assert result.documents == ("Law", "Law")
    assert (result.input_tokens, result.output_tokens) == (3, 2)
    assert result.latency_ms >= 0


def test_the_same_question_is_queued_once(lab: Lab) -> None:
    lab.begin(chain(CHAT, node("reply", "reply", message="Hi")))

    assert len(lab.bench.queue.sent) == 1
    run = lab.bench.service.runs.load(lab.bench.queue.sent[0])
    assert run is not None
    assert run.summary.trigger is RunTrigger.EVALUATION
    assert (run.start["message"]["text"], run.start["message"]["history"]) == ("Is it legal?", [])


def test_a_workflow_with_fields_answers_with_its_end(lab: Lab) -> None:
    schema = {"type": "object", "properties": {"ask": {"type": "string"}}, "required": ["ask"]}
    result = lab.ask(
        chain(
            node("start", "start", inputs=schema),
            node("end", "end", outputs=[{"name": "said", "value": "Heard {{start.inputs.ask}}"}]),
        ),
        field="ask",
    )

    assert (result.answer, result.contexts, result.tools) == ("Heard Is it legal?", (), ())


@pytest.mark.parametrize(
    ("steps", "error"),
    [
        ([node("done", "template", text="Unsaid")], "workflow_gave_no_answer"),
        ([node("stop", "stop_error", code="too_hard", message="No.")], "too_hard"),
    ],
)
def test_a_run_without_an_answer_failed(lab: Lab, steps: list[dict[str, Any]], error: str) -> None:
    # The Reply is there, so the workflow may be published, but this run does not come to it.
    gate = node("gate", "condition", match="all", rules=[{"left": "a", "operator": "equals", "right": "b"}])
    nodes, edges = chain(CHAT, gate)
    nodes += [node("reply", "reply", message="Hi"), *steps]
    edges += [
        {"source": "gate", "handle": "true", "target": "reply"},
        {"source": "gate", "handle": "false", "target": steps[0]["key"]},
    ]

    assert lab.ask((nodes, edges)).error_code == error


def test_passages_found_for_every_item_are_kept_once(lab: Lab) -> None:
    each = {**node("each", "for_each", list="{{list.text}}"), "version": 2}
    find = {**node("find", "knowledge", knowledge_base_ids=[str(uuid4())], query="{{item}}"), "parent": "each"}
    nodes, edges = chain(CHAT, node("list", "template", text='["fines", "notice"]'), each)
    edges.append({"source": "each", "handle": "out", "target": "reply"})

    result = lab.ask(([*nodes, find, node("reply", "reply", message="Done")], edges))

    assert result.contexts == ("About fines", "Shared", "About notice")


def test_a_sub_workflow_counts_as_part_of_the_answer(lab: Lab) -> None:
    child = lab.another_workflow()
    lab.draft(
        chain(
            node("start", "start"),
            node("write", "llm", model=MODEL, message="inner"),
            node("end", "end", outputs=[{"name": "text", "value": "{{write.text}}"}]),
        ),
        child,
        version=4,
    )
    call = node("call", "execute_workflow", workflow_id=str(child), version=4)
    graph = chain(CHAT, call, node("reply", "reply", message="{{call.outputs.text}}"))

    result = lab.ask(graph)

    assert (result.answer, result.input_tokens, result.output_tokens) == ("INNER", 3, 2)


def test_a_run_that_never_started_is_missing(lab: Lab) -> None:
    with pytest.raises(AnswerRunMissingError):
        lab.trials.result(lab.bench.workspace_id, uuid4())
    run_id = lab.begin(chain(CHAT, node("reply", "reply", message="Hi")))
    with pytest.raises(AnswerRunMissingError):
        lab.trials.result(cast(Any, uuid4()), run_id)


def test_a_stopped_run_gives_no_answer(lab: Lab) -> None:
    run_id = lab.begin(chain(CHAT, node("reply", "reply", message="Hi")))
    lab.trials.stop(lab.bench.workspace_id, run_id)
    lab.trials.stop(lab.bench.workspace_id, uuid4())

    result = lab.trials.result(lab.bench.workspace_id, run_id)
    assert result is not None
    assert result.error_code == "workflow_stopped"


def test_an_evaluation_neither_claims_items_nor_holds_back_a_schedule(lab: Lab) -> None:
    run_id = WorkflowRunId(lab.begin(chain(CHAT, node("reply", "reply", message="Hi"))))
    resources = cast(Any, lab.bench.service.steps.resources)

    assert not lab.bench.service.runs.has_open(lab.bench.workflow_id)
    for _ in range(2):
        assert resources.claim(lab.bench.workspace_id, run_id, "seen", "item 1")
    ordinary = lab.bench.queued(*chain(node("start", "start")))
    assert resources.claim(lab.bench.workspace_id, ordinary, "seen", "item 1")
    assert lab.bench.service.runs.has_open(lab.bench.workflow_id)


def test_writing_and_waiting_steps_are_named(lab: Lab) -> None:
    child = uuid4()
    lab.draft(
        chain(node("start", "start"), node("pay", "tool", tool="bank__pay", mode="approval"), node("end", "end")),
        child,
        version=2,
    )
    graph = chain(
        CHAT,
        node("look", "http_request", method="GET", url="https://example.com"),
        node("post", "http_request", method="POST", url="https://example.com"),
        node("confirm", "ask", kind="confirm", message="Go?", wait_hours=1),
        node("call", "execute_workflow", workflow_id=str(child), version=2),
        node("reply", "reply", message="Sure?", wait=True),
    )

    facts = lab.facts(graph)

    assert "post" in facts.writes
    assert "Child › pay" in facts.writes
    assert not {"confirm", "call", "reply"} & set(facts.writes)
    assert facts.waits == ("confirm", "reply", "Child › pay")


def test_a_reply_alone_changes_nothing_outside(lab: Lab) -> None:
    facts = lab.facts(chain(CHAT, node("reply", "reply", message="Hi")))
    assert (facts.takes_chat, facts.writes, facts.waits) == (True, (), ())


@pytest.mark.parametrize(
    ("properties", "required", "default"),
    [
        ({"ask": {"type": "string"}}, [], "ask"),
        ({"ask": {"type": "string"}, "note": {"type": "string"}}, ["ask"], "ask"),
        ({"ask": {"type": "string"}, "note": {"type": "string"}}, [], None),
        ({"day": {"type": "string", "format": "date"}, "size": {"type": "integer"}}, [], None),
    ],
)
def test_the_field_that_takes_the_question(
    lab: Lab, properties: dict[str, Any], required: list[str], default: str | None
) -> None:
    schema = {"type": "object", "properties": properties, "required": required}
    end = node("end", "end", outputs=[{"name": "said", "value": "Hi"}])
    facts = lab.facts(chain(node("start", "start", inputs=schema), end))
    assert facts.default_field == default


def test_a_draft_with_problems_is_refused(lab: Lab) -> None:
    lab.draft(chain(CHAT, node("write", "llm", message="Hi")))
    with pytest.raises(InvalidWorkflowError):
        lab.trials.copy(lab.bench.workspace_id, lab.bench.workflow_id, None)


def test_waiting_for_an_agent_is_part_of_the_time(lab: Lab) -> None:
    run_id = lab.begin(chain(CHAT, node("reply", "reply", message="Hi")))
    lab.bench.service.advance(WorkflowRunId(run_id))
    [first, *_] = lab.bench.service.runs.node_runs(WorkflowRunId(run_id))
    run = lab.bench.service.runs.load(WorkflowRunId(run_id))
    assert run is not None
    assert run.summary.finished_at is not None
    assert first.started_at is not None

    result = lab.trials.result(lab.bench.workspace_id, run_id)
    assert result is not None
    assert timedelta(milliseconds=result.latency_ms) <= run.summary.finished_at - first.started_at + timedelta(
        seconds=1
    )


LABELLED = {
    "output_schema": {
        "type": "object",
        "properties": {"kind": {"type": "string"}, "more": {"type": "array", "items": {"type": "string"}}},
    }
}


def test_the_values_of_steps_are_reported_for_checks(lab: Lab) -> None:
    gate = node("gate", "condition", match="all", rules=[{"left": "a", "operator": "equals", "right": "a"}])
    nodes, edges = chain(CHAT, node("note", "template", text="luat"), gate)
    nodes += [node("reply", "reply", message="Hi"), node("other", "template", text="x")]
    edges += [
        {"source": "gate", "handle": "true", "target": "reply"},
        {"source": "gate", "handle": "false", "target": "other"},
    ]
    run_id = lab.begin((nodes, edges))
    lab.bench.service.advance(WorkflowRunId(run_id))

    result = lab.trials.result(lab.bench.workspace_id, run_id, ["note.text", "note.size", "other.text", "gone.text"])

    assert result is not None
    assert result.steps == {"note.text": "luat", "note.size": None, "other.text": None}
    assert result.documents == ()


def test_steps_that_give_one_value_are_offered(lab: Lab) -> None:
    each = {**node("each", "for_each", list="{{list.text}}"), "version": 2}
    inside = {**node("inner", "template", text="{{item}}"), "parent": "each"}
    kind = node("kind", "llm", model=MODEL, message="Which?", structured=LABELLED)
    nodes, edges = chain(CHAT, kind, node("list", "template", text="[]"), each)
    edges.append({"source": "each", "handle": "out", "target": "reply"})

    facts = lab.facts(([*nodes, inside, node("reply", "reply", message="Hi")], edges))

    offered = {step.key: step.paths for step in facts.steps}
    assert offered["kind"][0] == "structured.kind"
    assert "structured.more" not in offered["kind"]
    assert offered["list"] == ("text",)
    assert not {"inner", "each", "start", "reply"} & offered.keys()
