"""A package that hands an evaluated approach to whoever builds the real product (spec EX-01).

Everything comes from what the evaluation stored and from what the admin writes in a short form. No model is called,
so nothing is made up: what is not known says so.
"""

import csv
import io
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import starmap
from typing import Any
from uuid import UUID

from domain.workflows.graph import Graph, parse
from enums.evaluation import ACTIVE_EVALUATIONS
from enums.knowledge import RetrievalMethod
from enums.workflows import NodeType
from libs.caller import AdminCaller, WorkspaceId
from services.evaluation import handoff_flow as flow
from services.evaluation.handoff_behavior import BEHAVIORS, Used
from services.evaluation.handoff_steps import CHECK_NOTES, METRIC_NOTES
from services.evaluation.question_files import HEADERS, SEPARATOR
from services.evaluation.run_contracts import (
    AgentVariant,
    Certainty,
    Check,
    Evaluation,
    EvaluationActiveError,
    EvaluationId,
    EvaluationsError,
    EvaluationStore,
    InvalidEvaluationError,
    KnowledgeVariant,
    StoredAnswer,
    Variant,
    WorkflowAnswers,
    WorkflowVariant,
)
from services.evaluation.summary import EvaluationSummary, VerdictCount, summarize
from services.knowledge.contracts import AppRetrievalSettings
from services.workflows.contracts import WorkflowId, WorkflowsError

MAX_NOTE = 20_000
NOT_GIVEN = "_Not given. Ask the person before you decide anything that depends on it._"
LETTERS = "ABCD"


class HandoffUnavailableError(EvaluationsError):
    message = "This evaluation was made before Dawkeep kept what a package needs. Run it again to export it."


@dataclass(frozen=True, slots=True)
class HandoffInput:
    variant: int
    problem: str = ""
    """What the product is for, in the admin's words."""
    rejected: str = ""
    """Why the other variants were not chosen."""
    needs: str = ""
    """What the new product has to do that Dawkeep cannot."""
    with_questions: bool = False


@dataclass(frozen=True, slots=True)
class HandoffFile:
    path: str
    content: str


@dataclass(frozen=True, slots=True)
class _Material:
    evaluation: Evaluation
    summary: EvaluationSummary
    variant: Variant
    snapshot: Mapping[str, Any]
    graph: Graph | None
    called: Sequence[tuple[Mapping[str, Any], Graph | None]]
    """Sub-workflows; None for a version that is gone."""
    names: Mapping[str, str]
    """Names of knowledge bases, agents, and workflows, by id."""


@dataclass(frozen=True, slots=True)
class HandoffService:
    store: EvaluationStore
    workflows: WorkflowAnswers

    def package(self, caller: AdminCaller, evaluation_id: EvaluationId, wanted: HandoffInput) -> list[HandoffFile]:
        """The files, for the preview and for the archive.

        Raises `EvaluationNotFoundError`, `EvaluationActiveError`, `InvalidEvaluationError`, or
        `HandoffUnavailableError`."""
        workspace_id = caller.workspace_id
        evaluation = self.store.get(workspace_id, evaluation_id)
        if evaluation.status in ACTIVE_EVALUATIONS:
            raise EvaluationActiveError
        if not 0 <= wanted.variant < len(evaluation.variants):
            raise InvalidEvaluationError("Choose a variant of this evaluation.")
        if any(len(text) > MAX_NOTE for text in (wanted.problem, wanted.rejected, wanted.needs)):
            raise InvalidEvaluationError(f"A text may have at most {MAX_NOTE} characters.")
        snapshot = self.store.snapshot(workspace_id, evaluation_id, wanted.variant)
        if not snapshot:
            raise HandoffUnavailableError
        summary = summarize(evaluation, self.store.scores(workspace_id, evaluation_id))
        material = self._material(workspace_id, evaluation, summary, wanted.variant, snapshot)
        files = [
            HandoffFile("README.md", _readme(material, wanted)),
            *_flow_files(material),
            HandoffFile("BEHAVIOR.md", _behavior(material)),
            HandoffFile("EVIDENCE.md", _evidence(material, wanted)),
            HandoffFile("BUILD.md", _build(material, wanted)),
            HandoffFile("config.json", flow.as_json(_config(material)) + "\n"),
        ]
        if wanted.with_questions:
            files.append(HandoffFile("questions.csv", _questions(self.store.answers(workspace_id, evaluation_id))))
        return files

    def _material(
        self,
        workspace_id: WorkspaceId,
        evaluation: Evaluation,
        summary: EvaluationSummary,
        index: int,
        snapshot: Mapping[str, Any],
    ) -> _Material:
        raw = snapshot.get("graph")
        listed = snapshot.get("sub_workflows", [])
        named = [*_bases(snapshot), *snapshot.get("agents", []), *listed]
        return _Material(
            evaluation=evaluation,
            summary=summary,
            variant=evaluation.variants[index],
            snapshot=snapshot,
            graph=_graph(raw) if raw else None,
            called=[(called, self._sub_workflow(workspace_id, called)) for called in listed],
            names={item["id"]: item["name"] for item in named if item.get("id")},
        )

    def _sub_workflow(self, workspace_id: WorkspaceId, called: Mapping[str, Any]) -> Graph | None:
        try:
            copy = self.workflows.copy(workspace_id, WorkflowId(UUID(called["id"])), called["version"])
        except WorkflowsError:
            return None
        return _graph(copy.graph)


def archive(files: Sequence[HandoffFile]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as packed:
        for item in files:
            packed.writestr(item.path, item.content)
    return data.getvalue()


def _graph(raw: Mapping[str, Any]) -> Graph:
    return parse(raw, len(raw.get("nodes", [])) or 1)


def _bases(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Every knowledge base the approach reads, those of agents included."""
    agents = [*snapshot.get("agents", []), *([snapshot["agent"]] if snapshot.get("agent") else [])]
    found = [
        *snapshot.get("knowledge_bases", []),
        *(base for agent in agents for base in agent.get("knowledge_bases", [])),
    ]
    return list({base["id"]: base for base in found}.values())


def _given(text: str) -> str:
    return text.strip() or NOT_GIVEN


def _title(variant: Variant) -> str:
    name = flow.cell(variant.name)
    if isinstance(variant, AgentVariant):
        return f"{name} (agent, {flow.cell(variant.model.model)})"
    if isinstance(variant, KnowledgeVariant):
        return f"{name} (search only, {variant.method}, top {variant.top_k})"
    return f"{name} (workflow, {'draft' if variant.version is None else f'version {variant.version}'})"


# ---------- README, BUILD ----------


def _readme(material: _Material, wanted: HandoffInput) -> str:
    listed = [
        "1. `FLOW.md`: how the approach works, step by step",
        "2. `prompts/` and `schemas/`: word for word what the models got",
        "3. `BEHAVIOR.md`: what Dawkeep did silently and the new product has to do itself",
        "4. `EVIDENCE.md`: what was measured, and what was tried and not chosen",
        "5. `config.json`: models, search, and how documents were split",
        "6. `BUILD.md`: what to build, and when it is done",
    ]
    if wanted.with_questions:
        listed.append("7. `questions.csv`: the questions it was measured with")
    return f"""# Handoff: {_title(material.variant)}

This package describes an approach that was built, run, and measured in Dawkeep. Use it to build the real product. It
is a description, not code, and it asks for no particular framework.

## The problem

{_given(wanted.problem)}

## The chosen approach

{_title(material.variant)}, chosen after an evaluation with {_question_count(material)} questions.

## Read in this order

{chr(10).join(listed)}

## Rules for whoever builds this

- Do not propose an approach again that `EVIDENCE.md` lists as not chosen, unless you can say what has changed.
- Where a file says "Not given", ask. Do not guess.
- Texts between `{{{{` and `}}}}` are variables: `{{{{step.field}}}}` is a value an earlier step gave.
- Prompts are data that was tested. Changing one means measuring again.
- `[removed]` stands for a key or an address that was left out on purpose.
"""


def _build(material: _Material, wanted: HandoffInput) -> str:
    summary = material.summary.variants[material.evaluation.variants.index(material.variant)]
    goals = [
        f"- {name}: at least {value}"
        for name, value in _results(material, summary)
        if value != "–" and not value.startswith("0 of ")
    ]
    if summary.mean_latency_ms is not None:
        goals.append(f"- Average time per answer: about {summary.mean_latency_ms / 1000:.1f} s, on Dawkeep's server")
    questions = "`questions.csv`" if wanted.with_questions else "the same questions, which are not in this package: ask"
    return f"""# What to build

## Beyond what was tested

{_given(wanted.needs)}

## Not covered by the test

- Each question was asked alone, in a new conversation. Follow-up questions were not measured.
- Load, sign-in, permissions, storage of conversations, and monitoring are up to the new product.
- Keys and connections are not in this package.

## Done when

The new product reaches these numbers with {questions}:

{chr(10).join(goals) or "- No score was measured. Agree on how to judge the answers first."}

With few questions, one answer more or less moves a number a lot. Treat small gaps as equal.
"""


# ---------- FLOW ----------


def _flow_files(material: _Material) -> list[HandoffFile]:
    files = flow.FlowFiles()
    if material.graph is None:
        text = _simple_flow(material, files)
    else:
        text = _workflow_part(material.graph, material.names, "", files)
        for number, (called, graph) in enumerate(material.called, start=1):
            head = f"\n\n# Sub-workflow: {flow.cell(called['name'])}, version {called['version']}\n\n"
            text += head + (
                _workflow_part(graph, material.names, f"sub{number}_", files)
                if graph
                else "This version was deleted, so its steps are not known. Ask."
            )
    written = list(starmap(HandoffFile, (*files.prompts.items(), *files.schemas.items())))
    return [HandoffFile("FLOW.md", f"# How it works\n\n{text}\n"), *written]


def _workflow_part(graph: Graph, names: Mapping[str, str], folder: str, files: flow.FlowFiles) -> str:
    return (
        f"{flow.fenced(flow.diagram(graph), 'mermaid')}\n\n"
        "A step runs when every path to it is decided and at least one was taken.\n\n"
        f"## Steps\n\n{flow.steps(graph, names, folder, files)}"
    )


def _simple_flow(material: _Material, files: flow.FlowFiles) -> str:
    variant = material.variant
    if not isinstance(variant, AgentVariant):
        chart = 'flowchart TD\n  question["Question"] --> search[("Search")] --> passages["Passages"]'
        return f"{flow.fenced(chart, 'mermaid')}\n\nOnly a search was tested. No model writes an answer."
    files.prompts["prompts/agent.md"] = flow.without_secrets(variant.prompt, {}) + "\n"
    agent = material.snapshot.get("agent", {})
    tools = agent.get("tools") or []
    asks = agent.get("retrieval", {}).get("retrieval_mode") == "agent_driven"
    search = (
        "The model decides when to search, and may search several times."
        if asks
        else "Every question searches first; the passages go into the prompt at `{{knowledge}}`, or after it."
    )
    first = 'search[("Search")] --> ' if _bases(material.snapshot) else ""
    chart = f'flowchart TD\n  question["Question"] --> {first}model["Model"] --> answer["Answer"]'
    if tools or asks:
        chart += '\n  model -->|calls| tools["Tools"] --> model'
    used = material.evaluation.use_tools
    lines = [
        flow.fenced(chart, "mermaid"),
        "",
        "- Prompt: `prompts/agent.md`",
        f"- Search: {search if _bases(material.snapshot) else 'none, the agent has no knowledge base.'}",
        f"- Tools: {', '.join(f'`{flow.cell(name)}`' for name in tools) or 'none'}"
        f"{'' if used else '. They were turned off in the evaluation'}",
    ]
    return "\n".join(lines)


# ---------- BEHAVIOR, config ----------


def _used(material: _Material) -> Used:
    graphs = [graph for graph in (material.graph, *(graph for _, graph in material.called)) if graph]
    kinds = frozenset(node.type for graph in graphs for node in graph.nodes)
    agent = material.snapshot.get("agent", {})
    searches = _searches(material, graphs)
    hybrid = [search for search in searches if search.get("method", "hybrid") == RetrievalMethod.HYBRID]
    tools = bool(agent.get("tools")) or bool(kinds & {NodeType.TOOL, NodeType.AGENT})
    chat = any(node.settings.get("chat") is not None for graph in graphs for node in graph.nodes)
    return Used(
        agent=isinstance(material.variant, AgentVariant),
        steps=kinds,
        chat=chat,
        retrieval=(hybrid or searches or [{}])[0],
        bases=_bases(material.snapshot),
        hybrid=bool(hybrid),
        tools=tools,
    )


def _searches(material: _Material, graphs: Sequence[Graph]) -> list[Mapping[str, Any]]:
    """How each search of the approach is set. What is missing has its default."""
    variant = material.variant
    if isinstance(variant, KnowledgeVariant):
        return [{"method": variant.method}]
    agents = [material.snapshot.get("agent", {}), *material.snapshot.get("agents", [])]
    return [
        *(agent.get("retrieval", {}) for agent in agents if agent.get("knowledge_bases")),
        *(node.settings for graph in graphs for node in graph.nodes if node.type is NodeType.KNOWLEDGE),
    ]


def _behavior(material: _Material) -> str:
    used = _used(material)
    parts = [f"## {item.title}\n\n{item.text(used)}" for item in BEHAVIORS if item.applies(used)]
    head = "# What happens without being drawn\n\nOnly what this approach uses is listed."
    return "\n\n".join([head, *(parts or ["Nothing special."])]) + "\n"


def _config(material: _Material) -> dict[str, Any]:
    variant = material.variant
    chosen: dict[str, Any] = {"kind": variant.kind.value, "name": variant.name}
    if isinstance(variant, AgentVariant):
        chosen["model"] = {"provider": variant.model.provider, "model": variant.model.model}
        agent = material.snapshot.get("agent", {})
        if _bases(material.snapshot):
            chosen["retrieval"] = {**asdict(AppRetrievalSettings()), **agent.get("retrieval", {})}
        if agent.get("tools"):
            chosen["tools"] = agent["tools"]
        if filters := agent.get("filters"):
            chosen["filters"] = {material.names.get(base, base): rules for base, rules in filters.items()}
    elif isinstance(variant, WorkflowVariant):
        chosen["version"] = variant.version
        chosen["steps"] = {
            node.key: node.settings["model"]
            for node in (material.graph.nodes if material.graph else ())
            if isinstance(node.settings.get("model"), Mapping)
        }
    else:
        chosen |= {"method": variant.method, "top_k": variant.top_k, "score_threshold": variant.score_threshold}
    agents = [
        {k: v for k, v in agent.items() if k not in {"id", "knowledge_bases"}}
        for agent in material.snapshot.get("agents", [])
    ]
    bases = [{k: v for k, v in base.items() if k != "id"} for base in _bases(material.snapshot)]
    found = {"approach": chosen, "agents_used_by_steps": agents, "knowledge_bases": bases}
    return flow.without_secrets(found, material.names)


# ---------- EVIDENCE ----------


def _question_count(material: _Material) -> int:
    evaluation = material.evaluation
    return evaluation.counts.total // (len(evaluation.variants) * evaluation.repeats)


def _check_name(check: Check) -> str:
    limit = None if check.number is None else f"{check.number:g}"
    settings = (check.text, limit, check.step and f"{check.step}.{check.path}")
    return " ".join([check.kind.value, *(str(value) for value in settings if value is not None)])


def _meanings(evaluation: Evaluation) -> list[str]:
    kinds = dict.fromkeys(check.kind for check in evaluation.checks)
    return [
        *(f"- `{metric}`: {METRIC_NOTES[metric]}" for metric in evaluation.metrics),
        *(f"- `{kind}`: {CHECK_NOTES[kind]}" for kind in kinds),
    ]


def _share(count: VerdictCount) -> str:
    return f"{count.passed} of {count.judged} passed" if count.judged else "–"


def _criterion_name(evaluation: Evaluation, index: int | None) -> str:
    return "Criteria of single questions" if index is None else f"Criterion: {evaluation.criteria[index]}"


def _results(material: _Material, summary: Any) -> list[tuple[str, str]]:
    """Every measured thing with this variant's result."""
    evaluation = material.evaluation
    means = [(mean.metric.value, "–" if mean.mean is None else f"{mean.mean:.2f}") for mean in summary.means]
    checks = [(f"Check: {_check_name(evaluation.checks[c.criterion or 0])}", _share(c)) for c in summary.checks]
    criteria = [(_criterion_name(evaluation, c.criterion), _share(c)) for c in summary.verdicts]
    return [*means, *checks, *criteria]


def _evidence(material: _Material, wanted: HandoffInput) -> str:
    evaluation, summaries = material.evaluation, material.summary.variants
    heads = [f"{LETTERS[i]}: {_title(v)}" for i, v in enumerate(evaluation.variants)]
    columns = [_results(material, summary) for summary in summaries]
    rows = [[flow.cell(name), *(column[i][1] for column in columns)] for i, (name, _) in enumerate(columns[0])]
    rows += [
        ["Tokens per answer", *(_per_answer(s.input_tokens + s.output_tokens, s.answered) for s in summaries)],
        ["Average time", *(_seconds(s.mean_latency_ms) for s in summaries)],
        ["Answers that failed", *(str(s.failed) for s in summaries)],
        [
            "Answers called good, wrong, not looked at",
            *(f"{c.good}, {c.wrong}, {c.review}" for c in evaluation.outcomes),
        ],
    ]
    table = [_row(["", *heads]), _row(["---"] * (len(heads) + 1)), *map(_row, rows)]
    others = [f"- {title}" for title, v in zip(heads, evaluation.variants, strict=True) if v != material.variant]
    judge = evaluation.judge
    return f"""# What was measured

- Questions: {_question_count(material)}, each asked {evaluation.repeats} time{"s" if evaluation.repeats > 1 else ""}
- Judge: {f"{judge.provider}, {judge.model}" if judge else "none, only rules"}
- Date: {evaluation.created_at:%Y-%m-%d}
- Chosen: {_title(material.variant)}

{chr(10).join(table)}

{chr(10).join(_meanings(evaluation))}

A judge is a model and makes mistakes. Scores run from 0 to 1. A dash means that nothing was measured.

## Which differences count

Every variant against A. "Could be chance" means: do not build a decision on it.

{chr(10).join(_differences(material)) or "- Nothing was compared, or the evaluation did not finish."}

## Tried and not chosen

{chr(10).join(others) or "- Nothing else was tried."}

Why not:

{_given(wanted.rejected) if others else "–"}
"""


def _differences(material: _Material) -> list[str]:
    evaluation, summary = material.evaluation, material.summary
    verdicts = [
        *((f"Check: {_check_name(evaluation.checks[c.criterion or 0])}", c) for c in summary.checks_comparison),
        *((_criterion_name(evaluation, c.criterion), c) for c in summary.criteria_comparison),
    ]
    named = [*((c.metric.value, c) for c in summary.comparison), *verdicts]
    return [
        f"- {LETTERS[c.variant]}, {flow.cell(name)}: better on {c.better}, worse on {c.worse}, same on {c.same} "
        f"questions{_sure(c.certainty) if c.better or c.worse else ''}"
        for name, c in named
        if c.compared
    ]


def _sure(certainty: Certainty | None) -> str:
    if certainty is None:
        return ""
    low, high = certainty.low, certainty.high
    between = f", on average between {low:+.2f} and {high:+.2f}" if low is not None and high is not None else ""
    return f". {'Clear' if certainty.clear else 'Could be chance'}{between}"


def _row(cells: Sequence[str]) -> str:
    return f"| {' | '.join(cells)} |"


def _per_answer(tokens: int, answers: int) -> str:
    return f"{tokens // answers:,}" if answers else "–"


def _seconds(milliseconds: int | None) -> str:
    return "–" if milliseconds is None else f"{milliseconds / 1000:.1f} s"


def _questions(answers: Sequence[StoredAnswer]) -> str:
    """In the form Dawkeep reads."""
    text = io.StringIO()
    rows = csv.writer(text, lineterminator="\n")
    rows.writerow(HEADERS)
    for item in {answer.position: answer for answer in answers}.values():
        wanted = item.expectations
        rows.writerow(
            [
                item.question,
                item.expected_answer or "",
                item.criterion or "",
                f"{SEPARATOR} ".join(wanted.must_contain),
                f"{SEPARATOR} ".join(wanted.documents),
                wanted.label or "",
            ]
        )
    return text.getvalue()
