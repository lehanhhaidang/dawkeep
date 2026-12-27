"""Warnings about a setup (spec EV-06, 3.7)."""

from typing import Any
from uuid import uuid4

from enums.evaluation import WarningCode
from libs.caller import AppId
from services.evaluation.contracts import ModelChoice
from services.evaluation.run_contracts import AgentVariant, NewEvaluation, Variant, WorkflowVariant
from services.evaluation.warnings import SetupWarning, warnings
from services.workflows.contracts import WorkflowId

LAW = {"name": "Law", "external": False, "ready_documents": 2}
FINE = {
    "retrieval": {"retrieval_mode": "agent_driven", "top_k": 10},
    "tools": ["search_knowledge"],
    "approval_tools": [],
    "knowledge_bases": [LAW],
}


def agent(model: str = "small") -> AgentVariant:
    return AgentVariant(AppId(uuid4()), "Support", "Help.", ModelChoice("openai", model))


FLOW = WorkflowVariant(WorkflowId(uuid4()), "Flow", 1, None)


def flow(top_k: int = 10, model: str = "small") -> dict[str, Any]:
    nodes = [
        {"type": "knowledge", "settings": {"top_k": top_k}},
        {"type": "llm", "settings": {"model": {"model": model}}},
        {"type": "llm", "settings": {"model": {"model": "unused"}}, "disabled": True},
    ]
    return {"graph": {"nodes": nodes}, "knowledge_bases": [LAW], "agents": []}


def found(*setups: tuple[Variant, dict[str, Any]], columns: tuple[str, ...] = (), **changes: Any) -> list[SetupWarning]:
    new = NewEvaluation(
        question_set=None,  # pyrefly: ignore[bad-argument-type]
        variants=tuple(v for v, _ in setups),
        snapshots=tuple(s for _, s in setups),
        metrics=(),
        judge=None,
        embedding=None,
        use_tools=changes.get("use_tools", True),
    )
    return warnings(new, columns, changes.get("fields", {}))


def test_a_sound_setup_has_none() -> None:
    assert found((agent(), {"agent": FINE}), (FLOW, flow())) == []


def test_an_agent_that_cannot_search_or_call() -> None:
    broken = {**FINE, "tools": ["send_mail"], "approval_tools": ["send_mail"]}
    codes = [
        SetupWarning(WarningCode.SEARCH_TOOL_MISSING, 0),
        SetupWarning(WarningCode.TOOL_NEEDS_APPROVAL, 0, ("send_mail",)),
    ]
    assert found((agent(), {"agent": broken})) == codes
    assert found((agent(), {"agent": broken}), use_tools=False) == codes[:1]
    assert found((agent(), {"agent": {**broken, "knowledge_bases": [], "approval_tools": []}})) == []


def test_an_empty_base_and_a_column_nobody_reads() -> None:
    empty = {
        **flow(),
        "knowledge_bases": [{**LAW, "ready_documents": 0}, {**LAW, "external": True, "ready_documents": 0}],
    }
    assert found((FLOW, empty), columns=("cv", "notes"), fields={0: ("cv",)}) == [
        SetupWarning(WarningCode.KNOWLEDGE_EMPTY, 0, ("Law",)),
        SetupWarning(WarningCode.COLUMN_UNUSED, 0, ("notes",)),
    ]


def test_two_sides_that_are_not_set_up_alike() -> None:
    assert found((agent("large"), {"agent": FINE}), (FLOW, flow(top_k=2))) == [
        SetupWarning(WarningCode.DIFFERENT_MODELS, None, ("large", "small")),
        SetupWarning(WarningCode.DIFFERENT_PASSAGES, None, ("10", "2")),
    ]
