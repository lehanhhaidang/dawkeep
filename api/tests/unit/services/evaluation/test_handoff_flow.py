"""Workflow graphs and settings in a handoff package (spec EX-01)."""

import json
import re

import pytest

from domain.workflows.graph import Graph, parse
from domain.workflows.nodes import REGISTRY
from enums.evaluation import CheckKind, MetricName
from enums.workflows import NodeType
from services.evaluation import handoff_flow as flow
from services.evaluation.handoff_behavior import BEHAVIORS, Used
from services.evaluation.handoff_steps import CHECK_NOTES, METRIC_NOTES, STEP_NOTES


def test_every_step_score_and_check_is_explained() -> None:
    assert set(STEP_NOTES) == set(NodeType)
    assert set(METRIC_NOTES) == set(MetricName)
    assert set(CHECK_NOTES) == set(CheckKind)


SECRET = "s3cr3t-value"


@pytest.mark.parametrize(
    "settings",
    [
        {"api_key": SECRET},
        {"headers": {"X-Shop-Pass": SECRET}},
        {"query": {"access_token": SECRET}},
        {"list": [{"name": "X-Auth-Token", "value": SECRET}]},
        {"url": f"https://shop.example/a?api_key={SECRET}&x=1"},
        {"url": f"https://me:{SECRET}@shop.example/a"},
        {"message": f"Use Bearer {SECRET}"},
        {"password": [SECRET]},
    ],
)
def test_secrets_are_left_out(settings: dict[str, object]) -> None:
    clean = json.dumps(flow.without_secrets(settings, {}))
    assert SECRET not in clean
    assert flow.REMOVED in clean


def test_the_random_part_of_a_webhook_address_is_left_out() -> None:
    clean = flow.without_secrets("https://hooks.example/services/T01/abcdef0123456789abcdef01", {})
    assert clean == f"https://hooks.example/services/T01/{flow.REMOVED}"


def test_what_is_no_secret_stays() -> None:
    settings = {
        "max_tokens": 5,
        "url": "https://shop.example/orders?id={{start.id}}",
        "headers": {"Content-Type": "application/json"},
        "text": "The secret of a good contract",
    }
    assert flow.without_secrets(settings, {}) == settings


def test_ids_become_names() -> None:
    settings = {"knowledge_base_ids": ["kb-1"], "agent_id": "gone", "chat": "{{start.chat.id}}"}
    assert flow.without_secrets(settings, {"kb-1": "Law"}) == {
        "knowledge_base_ids": ["Law"],
        "agent_id": "[chosen in Dawkeep]",
        "chat": "{{start.chat.id}}",
    }


def test_text_cannot_close_its_code_block() -> None:
    block = flow.fenced("a\n````\nb")
    assert block.startswith("`````\n")
    assert block.endswith("\n`````")


def graph() -> Graph:
    nodes = [
        {"key": "start", "type": "start", "title": "Start", "settings": {}},
        {
            "key": "kind",
            "type": "llm",
            "title": 'Which "kind"?',
            "settings": {
                "model": {"provider": "p", "model": "m"},
                "instructions": "Sort it.",
                "message": "{{start.message.text}}",
                "structured": {"output_schema": {"type": "object"}},
                "retry": 2,
            },
        },
        {"key": "each", "type": "for_each", "title": "Each", "settings": {}},
        {"key": "inner", "type": "template", "title": "Inner", "parent": "each", "settings": {"text": "x"}},
    ]
    nodes = [{"version": 1, **item} for item in nodes]
    edges = [
        {"source": "start", "handle": "out", "target": "kind"},
        {"source": "kind", "handle": "out", "target": "each"},
    ]
    return parse({"version": 1, "nodes": nodes, "edges": edges}, 10)


def test_the_diagram_draws_every_step_once() -> None:
    chart = flow.diagram(graph())
    assert re.findall(r"^ +(?:subgraph )?(\w+)[\[{(]", chart, re.MULTILINE) == ["start", "kind", "each", "inner"]
    assert "  kind --> each" in chart
    assert '["Which  kind ?"]' in chart


def test_prompts_and_schemas_become_files() -> None:
    files = flow.FlowFiles()
    text = flow.steps(graph(), {}, "", files)
    assert files.prompts == {
        "prompts/kind.md": "# Instructions\n\nSort it.\n\n# Message\n\n{{start.message.text}}\n",
    }
    assert json.loads(files.schemas["schemas/kind.json"]) == {"type": "object"}
    assert "`{{kind.structured.…}}`" in text
    assert "A failure is tried 2 more times, then ends the run as failed." in text
    assert "Sort it." not in text
    assert text.index("### Each") < text.index("### Inner")


def used(**changes: object) -> Used:
    nothing = {
        "agent": False,
        "steps": frozenset(),
        "chat": False,
        "retrieval": {},
        "bases": [],
        "hybrid": True,
        "tools": False,
    }
    return Used(**{**nothing, "hybrid": True, **changes})  # pyrefly: ignore[bad-argument-type]


def titles(what: Used) -> set[str]:
    return {item.title for item in BEHAVIORS if item.applies(what)}


def test_only_what_is_used_is_described() -> None:
    base = {"name": "Law", "chunk_mode": "general", "chunk_settings": {}, "embedding_model": None}
    assert titles(used()) == set()
    assert "Joining two searches" in titles(used(bases=[base]))
    assert "Joining two searches" not in titles(used(bases=[base], hybrid=False))
    assert "Follow-up questions" not in titles(
        used(bases=[base], agent=True, retrieval={"query_rewrite_enabled": False})
    )
    assert "Citations" not in titles(used(bases=[base]))
    assert "Citations" in titles(used(bases=[base], agent=True))
    assert "Which step runs next" in titles(used(steps=frozenset({NodeType.SWITCH})))
    for item in BEHAVIORS:
        assert item.text(used(bases=[base]))


def test_no_setting_of_a_step_is_taken_for_a_secret() -> None:
    names = {
        name
        for spec in REGISTRY.values()
        if spec.settings_model is not None
        for name in re.findall(r'"(\w+)": \{', json.dumps(spec.settings_model.model_json_schema()))
    }
    assert {"node_key", "a_key"} <= names
    assert {name for name in names if flow.without_secrets({name: "x"}, {}) == {name: flow.REMOVED}} == set()
