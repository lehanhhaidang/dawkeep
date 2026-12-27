"""Workflows as an evaluation asks them (spec EV-01).

A question starts an ordinary run with the trigger `evaluation`, on the graph the evaluation copied. Such a run is a
trial (`TRIALS`): its Reply steps give their text without sending it, and it leaves no trace outside, except for steps
that write on purpose, which `WorkflowFacts.writes` names before anything starts.
"""

import json
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from math import inf
from typing import Any
from uuid import UUID

from domain.workflows.checks import publish_problems
from domain.workflows.graph import Graph, GraphShapeError, Node, dump, parse
from domain.workflows.nodes import effect_of, outputs_of
from domain.workflows.values import VariableMissingError, as_text, lookup
from domain.workflows.variables import Reference
from enums.evaluation import PartProblem
from enums.workflows import Effect, NodeRunStatus, NodeType, WorkflowRunStatus
from libs.caller import WorkspaceId
from services.chat.contracts import RunId, RunStore
from services.evaluation.parts import ANSWER, Part, part, step_value
from services.evaluation.run_contracts import (
    AnswerNotStartedError,
    AnswerResult,
    AnswerRunMissingError,
    ClaimedAnswer,
    StepFact,
    WorkflowCopy,
    WorkflowFacts,
    WorkflowVariant,
)
from services.workflows.contracts import (
    InvalidGraphError,
    InvalidWorkflowError,
    WorkflowId,
    WorkflowNotFoundError,
    WorkflowsError,
    WorkflowStore,
)
from services.workflows.reports import Report
from services.workflows.run_contracts import (
    TERMINAL,
    InvalidInputsError,
    NodeRun,
    RunRecord,
    TooManyRunsError,
    TrialStart,
    WorkflowRunId,
)
from services.workflows.runs import WorkflowRunService

NO_ANSWER = "workflow_gave_no_answer"
DELETED = "workflow_deleted"
STOPPED = "workflow_stopped"
UNEXPECTED = "internal_error"
NO_RESULT = frozenset({NodeType.START, NodeType.END, NodeType.REPLY, NodeType.NO_OP})
"""A Reply and the End step are the answer, which is a part of its own."""
BRANCHES = frozenset({NodeType.SWITCH, NodeType.CONDITION})
"""What they give is the way they send the run."""
CALLS = frozenset({NodeType.EXECUTE_WORKFLOW})
HARMLESS = frozenset({NodeType.REPLY, NodeType.ASK})
"""Writing steps that are no action here: a Reply sends nothing, and a workflow that asks is refused."""


@dataclass
class _Gathered:
    """What the steps of a run and of its sub-workflows gave, in the order they started."""

    replies: list[str] = field(default_factory=list)
    contexts: dict[str, str] = field(default_factory=dict)
    """Passages, each once, with the document it was first found in."""
    tools: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, passages: Iterable[tuple[str, str]]) -> None:
        for text, document in passages:
            self.contexts.setdefault(text, document)


@dataclass(frozen=True, slots=True)
class WorkflowTrials:
    workflows: WorkflowStore
    runs: WorkflowRunService
    chats: RunStore

    def copy(self, workspace_id: WorkspaceId, workflow_id: WorkflowId, version: int | None) -> WorkflowCopy:
        record = self.workflows.get(workspace_id, workflow_id)
        raw = record.draft if version is None else self.workflows.version(workspace_id, workflow_id, version).graph
        graph = _checked(raw)
        inside = [(None, graph), *self._called(workspace_id, graph, {str(workflow_id)})]
        nodes = [(called, node) for called, part in inside for node in _steps(part)]
        named = [(f"{called['name']} › {_name(node)}" if called else _name(node), node) for called, node in nodes]
        start = next(node for node in graph.nodes if node.type is NodeType.START).settings
        schema: Mapping[str, Any] = start.get("inputs") or {}
        facts = WorkflowFacts(
            name=record.summary.name,
            takes_chat=start.get("chat") is not None,
            text_fields=tuple(k for k, v in schema.get("properties", {}).items() if _is_text(v)),
            required_fields=tuple(schema.get("required", ())),
            fields=tuple(schema.get("properties", ())),
            writes=_unique(name for name, node in named if _writes(node)),
            waits=_unique(name for name, node in named if _waits(node)),
            steps=tuple(
                StepFact(node.key, _name(node), paths)
                for node in graph.nodes
                if node.parent is None and not node.disabled and (paths := _paths(node))
            ),
        )
        return WorkflowCopy(
            facts=facts,
            graph=dump(graph),
            knowledge_base_ids=_ids(node.settings.get("knowledge_base_ids", ()) for _, node in nodes),
            agent_ids=_ids((node.settings.get("agent_id"),) for _, node in nodes if node.type is NodeType.AGENT),
            sub_workflows=tuple(called for called, _ in inside if called),
        )

    def _called(
        self, workspace_id: WorkspaceId, graph: Graph, seen: set[str]
    ) -> Iterator[tuple[Mapping[str, Any], Graph]]:
        """Every workflow the graph calls, directly or through another, each version once."""
        for node in _steps(graph):
            if node.type not in CALLS:
                continue
            target, version = str(node.settings["workflow_id"]), int(node.settings["version"])
            if f"{target}/{version}" in seen or target in seen:
                continue
            seen.add(f"{target}/{version}")
            workflow_id = WorkflowId(UUID(target))
            name = self.workflows.get(workspace_id, workflow_id).summary.name
            called = _checked(self.workflows.version(workspace_id, workflow_id, version).graph)
            yield {"id": target, "name": name, "version": version}, called
            yield from self._called(workspace_id, called, seen)

    def begin(
        self, workspace_id: WorkspaceId, variant: WorkflowVariant, graph: Mapping[str, Any], item: ClaimedAnswer
    ) -> bool:
        assert item.workflow_run_id is not None
        run_id = WorkflowRunId(item.workflow_run_id)
        start: Mapping[str, Any] = next((n["settings"] for n in graph["nodes"] if n["type"] == NodeType.START), {})
        asks = variant.question_field is None and start.get("chat") is not None
        inputs = typed(start.get("inputs") or {}, item.inputs)
        if variant.question_field is not None:
            inputs[variant.question_field] = item.question
        trial = TrialStart(
            workspace_id,
            variant.workflow_id,
            variant.version,
            graph,
            run_id,
            question=item.question if asks else None,
            inputs=inputs,
        )
        try:
            self.runs.start_trial(trial)
        except TooManyRunsError:
            return False
        except InvalidInputsError as error:
            raise AnswerNotStartedError("invalid_inputs") from error
        except WorkflowNotFoundError as error:
            raise AnswerNotStartedError(DELETED) from error
        except WorkflowsError as error:
            raise AnswerNotStartedError(UNEXPECTED) from error
        return True

    def published(self, workspace_id: WorkspaceId, workflow_id: WorkflowId) -> int | None:
        return self.workflows.get(workspace_id, workflow_id).summary.published_version

    def stop(self, workspace_id: WorkspaceId, run_id: UUID) -> None:
        self.runs.stop_for_agent(workspace_id, run_id)

    def result(self, workspace_id: WorkspaceId, run_id: UUID, values: Sequence[str] = ()) -> AnswerResult | None:
        run = self.runs.runs.load(WorkflowRunId(run_id))
        if run is None or run.workspace_id != workspace_id:
            raise AnswerRunMissingError
        if run.summary.status not in TERMINAL:
            return None
        gathered = _Gathered()
        steps = self._gather(run, gathered)
        answer = _answer(run, gathered)
        return AnswerResult(
            answer=answer,
            contexts=tuple(gathered.contexts),
            documents=tuple(gathered.contexts.values()),
            steps=_values(run, steps, values),
            tools=tuple(gathered.tools),
            error_code=_error(run, answer),
            input_tokens=gathered.input_tokens,
            output_tokens=gathered.output_tokens,
            latency_ms=_waited(run, steps),
            parts=(*_parts(run, steps), part(ANSWER, "", "answer", answer)),
        )

    def _gather(self, run: RunRecord, found: _Gathered) -> Sequence[NodeRun]:
        kinds = {node["key"]: NodeType(node["type"]) for node in run.graph.get("nodes", [])}
        titles = {node["key"]: node.get("title") or node["key"] for node in run.graph.get("nodes", [])}
        steps = sorted(self.runs.runs.node_runs(run.summary.id), key=_started)
        for step in steps:
            found.input_tokens += step.input_tokens
            found.output_tokens += step.output_tokens
            key = step.key.rpartition(":")[2]  # `each:2:ask` is the step `ask` of an item
            kind = kinds.get(key)
            if kind in CALLS:
                self._gather_child(run, step, found)
            if step.status is not NodeRunStatus.SUCCEEDED:
                continue
            if kind is NodeType.REPLY:
                found.replies.append(str(step.outputs.get("message", "")).strip())
            elif kind is NodeType.KNOWLEDGE:
                found.add((p["text"], p["document"]) for p in step.outputs.get("passages", []))
            elif kind is NodeType.TOOL:
                found.tools.append(titles[key])
            elif kind is NodeType.AGENT:
                self._gather_agent(step, found)
        return steps

    def _gather_child(self, run: RunRecord, step: NodeRun, found: _Gathered) -> None:
        child_id = step.outputs.get("run_id")
        child = self.runs.runs.load(WorkflowRunId(UUID(str(child_id)))) if child_id else None
        if child is not None and child.execution.get("parent_id") == str(run.summary.id):
            self._gather(child, found)

    def _gather_agent(self, step: NodeRun, found: _Gathered) -> None:
        rows = [step.outputs, *(item.get("json", {}) for item in step.outputs.get("items", []))]
        for chat_run in dict.fromkeys(row["chat_run_id"] for row in rows if row.get("chat_run_id")):
            asked = self.chats.load(RunId(UUID(str(chat_run))))
            if asked is not None:
                found.add((source.content, source.document_name) for source in asked.sources)
                found.tools.extend(call.tool for call in asked.tool_calls)


def _checked(raw: Mapping[str, Any]) -> Graph:
    try:
        graph = parse(raw, len(raw.get("nodes", [])) or 1)
    except GraphShapeError as error:
        raise InvalidGraphError(error.reason) from error
    if problems := publish_problems(graph):
        raise InvalidWorkflowError(problems)
    return graph


def _steps(graph: Graph) -> Iterator[Node]:
    """What can run. An older For-each or Loop holds its step in its settings, which counts as a step too."""
    off = {node.key for node in graph.nodes if node.disabled}
    for node in graph.nodes:
        if node.disabled or node.parent in off:
            continue
        yield node
        step = node.settings.get("step")
        if node.type in {NodeType.FOR_EACH, NodeType.LOOP} and isinstance(step, Mapping):
            yield Node(node.key, NodeType(step["type"]), node.title, step.get("settings", {}), node.position)


def _name(node: Node) -> str:
    return node.title or node.key


def _paths(node: Node) -> tuple[str, ...]:
    """The single values a step gives, those of a result with a fixed shape by their own names."""
    if node.type in {NodeType.START, NodeType.END, NodeType.REPLY}:
        return ()
    shape = (node.settings.get("structured") or {}).get("output_schema") or {}
    named = [
        f"structured.{name}"
        for name, schema in shape.get("properties", {}).items()
        if schema.get("type") not in {"object", "array"}
    ]
    return (*named, *sorted(outputs_of(node) - {"items", "structured", "passages", "results"}))


def _values(run: RunRecord, steps: Sequence[NodeRun], wanted: Sequence[str]) -> dict[str, str | None]:
    """`step.path` of the workflow's own steps. None when the step did not run or has no such value; a step the
    workflow does not have is left out."""
    known = {node["key"] for node in run.graph.get("nodes", [])}
    scope = {step.key: step.outputs for step in steps if step.status is NodeRunStatus.SUCCEEDED}
    found: dict[str, str | None] = {}
    for name in wanted:
        key, *path = name.split(".")
        if key not in known:
            continue
        try:
            found[name] = as_text(lookup(scope, Reference(key, tuple(path))))
        except VariableMissingError:
            found[name] = None
    return found


def _writes(node: Node) -> bool:
    if node.type in HARMLESS or node.type in CALLS or node.settings.get("step"):
        return False
    return effect_of(node) is Effect.WRITE


def _waits(node: Node) -> bool:
    settings = node.settings
    if node.type is NodeType.REPLY:
        return settings.get("wait") is True
    if node.type is NodeType.TOOL:
        return settings.get("mode") == "approval"
    if node.type is NodeType.AGENT:
        return any(tool.get("mode") == "approval" for tool in settings.get("tools", []))
    return node.type is NodeType.ASK


def _is_text(schema: Mapping[str, Any]) -> bool:
    """A field anyone may type into: no list of choices, and no format such as a date."""
    return schema.get("type") == "string" and not {"enum", "oneOf", "format"} & schema.keys()


def _unique(names: Iterator[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(names))


def _ids(groups: Iterator[Sequence[Any]]) -> tuple[UUID, ...]:
    return tuple(dict.fromkeys(UUID(str(raw)) for group in groups for raw in group if raw))


def _started(step: NodeRun) -> float:
    """For sorting; steps that never began come last."""
    return step.started_at.timestamp() if step.started_at else inf


def _answer(run: RunRecord, gathered: _Gathered) -> str:
    """What the person would have read: every Reply, or what the End step names when nothing replied."""
    if replies := [text for text in gathered.replies if text]:
        return "\n\n".join(replies)
    ends = (n for n in run.graph.get("nodes", []) if n.get("type") == NodeType.END)
    if not run.outputs or not any(end.get("settings", {}).get("outputs") for end in ends):
        return ""
    return Report(run.summary.id).answer(succeeded=True, outputs=run.outputs)


def _parts(run: RunRecord, steps: Sequence[NodeRun]) -> list[Part]:
    """The results of the workflow's own steps, in the order they ran."""
    nodes = {node["key"]: node for node in run.graph.get("nodes", [])}
    found = []
    for step in steps:
        node = nodes.get(step.key)
        if node is None or node.get("parent") or node.get("disabled") or node["type"] in NO_RESULT:
            continue
        kind, name = NodeType(node["type"]), node.get("title") or step.key
        if step.status is NodeRunStatus.FAILED:
            told = ": ".join(text for text in (step.error_code, step.error_message) if text)
            found.append(part(step.key, name, kind, told, PartProblem.FAILED))
        elif step.status is NodeRunStatus.SUCCEEDED:
            value = (step.handle or "") if kind in BRANCHES else step_value(step.outputs)
            nothing = kind is NodeType.KNOWLEDGE and not step.outputs.get("passages")
            found.append(part(step.key, name, kind, value, PartProblem.NOTHING_FOUND if nothing else None))
    return found


def typed(schema: Mapping[str, Any], given: Mapping[str, str]) -> dict[str, Any]:
    """Texts from a spreadsheet as the Start fields want them. What does not fit stays text, and the Start step then
    says so. Columns that are no field are left out."""
    fields = schema.get("properties", {})
    return {name: _typed(fields[name], text) for name, text in given.items() if name in fields}


def _typed(schema: Mapping[str, Any], text: str) -> Any:
    kind = schema.get("type")
    try:
        if kind == "integer":
            return int(float(text)) if float(text).is_integer() else text
        if kind == "number":
            return float(text)
        if kind == "boolean":
            return {"true": True, "yes": True, "1": True, "false": False, "no": False, "0": False}[text.casefold()]
        if kind in {"object", "array"}:
            return json.loads(text)
    except (ValueError, KeyError, OverflowError):
        return text
    return text


def _error(run: RunRecord, answer: str) -> str | None:
    if run.summary.status is WorkflowRunStatus.STOPPED:
        return STOPPED
    if run.summary.status is not WorkflowRunStatus.SUCCEEDED:
        return run.summary.error_code or UNEXPECTED
    return None if answer else NO_ANSWER


def _waited(run: RunRecord, steps: Sequence[NodeRun]) -> int:
    """From the first step to the end of the run: what a person would have waited, without the time in the queue."""
    begun = [step.started_at for step in steps if step.started_at]
    if not begun or run.summary.finished_at is None:
        return 0
    return max(int((run.summary.finished_at - min(begun)).total_seconds() * 1000), 0)
