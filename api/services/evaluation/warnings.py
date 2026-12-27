"""What is probably wrong with a setup, before it costs anything (spec EV-06, 3.7).

Pure, from what the variants run with. A warning never stops a start: a difference may be what the admin wants to test.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import starmap
from typing import Any

from enums.evaluation import WarningCode
from enums.workflows import NodeType
from services.evaluation.run_contracts import AgentVariant, KnowledgeVariant, NewEvaluation, Variant, WorkflowVariant

DEFAULT_AGENT_TOP_K = 4
DEFAULT_STEP_TOP_K = 5


@dataclass(frozen=True, slots=True)
class SetupWarning:
    code: WarningCode
    variant: int | None
    """Index; None when it is about all of them."""
    names: tuple[str, ...] = ()
    """Tools, knowledge bases, columns, models, or numbers of passages, depending on the code."""


def warnings(new: NewEvaluation, columns: Sequence[str], fields: Mapping[int, Sequence[str]]) -> list[SetupWarning]:
    """`columns` are the inputs of the cases, `fields` the Start fields of the variants that are workflows."""
    found: list[SetupWarning] = []
    for index, (variant, snapshot) in enumerate(zip(new.variants, new.snapshots, strict=True)):
        if isinstance(variant, AgentVariant):
            found += _agent(index, snapshot.get("agent", {}), use_tools=new.use_tools)
        empty = tuple(b["name"] for b in _bases(snapshot) if not b["external"] and not b["ready_documents"])
        if empty:
            found.append(SetupWarning(WarningCode.KNOWLEDGE_EMPTY, index, empty))
        if index in fields and (unused := tuple(c for c in columns if c not in fields[index])):
            found.append(SetupWarning(WarningCode.COLUMN_UNUSED, index, unused))
    if len(new.variants) > 1:
        found += _differences(new)
    return found


def _agent(index: int, agent: Mapping[str, Any], *, use_tools: bool) -> Iterable[SetupWarning]:
    tools: Sequence[str] = agent.get("tools", ())
    searches_itself = agent.get("retrieval", {}).get("retrieval_mode") == "agent_driven"
    if searches_itself and agent.get("knowledge_bases") and "search_knowledge" not in tools:
        yield SetupWarning(WarningCode.SEARCH_TOOL_MISSING, index)
    waiting = tuple(agent.get("approval_tools", ()))
    if use_tools and waiting:
        yield SetupWarning(WarningCode.TOOL_NEEDS_APPROVAL, index, waiting)


def _bases(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    agents = [*snapshot.get("agents", []), *([snapshot["agent"]] if snapshot.get("agent") else [])]
    return [*snapshot.get("knowledge_bases", []), *(b for agent in agents for b in agent.get("knowledge_bases", []))]


def _differences(new: NewEvaluation) -> Iterable[SetupWarning]:
    models = list(starmap(_models, zip(new.variants, new.snapshots, strict=True)))
    named = {m for m in models if m}
    if len(named) > 1:
        yield SetupWarning(
            WarningCode.DIFFERENT_MODELS, None, tuple(sorted({model for group in named for model in group}))
        )
    passages = list(starmap(_passages, zip(new.variants, new.snapshots, strict=True)))
    used = [numbers for numbers in passages if numbers]
    if len(set(used)) > 1:
        yield SetupWarning(
            WarningCode.DIFFERENT_PASSAGES, None, tuple("/".join(map(str, numbers)) or "0" for numbers in passages)
        )


def _nodes(snapshot: Mapping[str, Any], kind: NodeType) -> list[Mapping[str, Any]]:
    nodes = snapshot.get("graph", {}).get("nodes", [])
    return [n.get("settings", {}) for n in nodes if n["type"] == kind and not n.get("disabled")]


def _models(variant: Variant, snapshot: Mapping[str, Any]) -> frozenset[str]:
    if isinstance(variant, AgentVariant):
        return frozenset({variant.model.model})
    if isinstance(variant, WorkflowVariant):
        own = {
            (s.get("model") or {}).get("model")
            for kind in (NodeType.LLM, NodeType.AGENT)
            for s in _nodes(snapshot, kind)
        }
        return frozenset(
            {str(m) for m in own if m} | {str(a["model"]) for a in snapshot.get("agents", []) if a["model"]}
        )
    return frozenset()


def _passages(variant: Variant, snapshot: Mapping[str, Any]) -> tuple[int, ...]:
    """How many passages each search brings, smallest first."""
    if isinstance(variant, KnowledgeVariant):
        return (variant.top_k,)
    if isinstance(variant, AgentVariant):
        agent = snapshot.get("agent", {})
        return (
            (int(agent.get("retrieval", {}).get("top_k", DEFAULT_AGENT_TOP_K)),) if agent.get("knowledge_bases") else ()
        )
    return tuple(sorted({int(s.get("top_k", DEFAULT_STEP_TOP_K)) for s in _nodes(snapshot, NodeType.KNOWLEDGE)}))
