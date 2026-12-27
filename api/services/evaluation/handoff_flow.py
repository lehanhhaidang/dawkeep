"""A workflow's graph as text and files for a handoff package (spec EX-01). Pure functions."""

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from domain.workflows.graph import Graph, Node, sorted_keys
from enums.workflows import NodeType
from services.evaluation.handoff_steps import STEP_NOTES

REMOVED = "[removed]"
_PRIVATE = re.compile(
    r"(access_?token|refresh_?token|api_?key|authorization|cookie|password|passwd|secret|private_?key|signature)"
    r"|(^|_)(token|key|credentials?|auth)$",
    re.IGNORECASE,
)
_NO_SECRET = frozenset({"node_key", "a_key", "b_key"})
"""Settings that end like a secret and name a step or a field."""
_OPEN_HEADERS = frozenset({"accept", "accept-language", "content-type", "user-agent"})
"""Headers whose value is never a key. Any other header may be one under a name nobody can guess."""
_ADDRESS = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_IN_PATH = re.compile(r"(?<=/)(?=[^/?#]*\d)(?=[^/?#]*[a-z])[^/?#{}]{20,}", re.IGNORECASE)
"""A long random part of an address, as in the webhooks of chat apps, which need no other key."""
_IN_ADDRESS = re.compile(r"(?i)([?&][^=&\s]*(?:key|token|secret|sig|signature|password)[^=&\s]*=)[^&\s\"']+")
_LOGIN = re.compile(r"(?i)(https?://)[^/\s:@]+:[^/\s@]+@")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[a-z0-9._~+/=-]{8,}")
_IDS = frozenset(
    {"agent_id", "connection_id", "credential_id", "file_id", "resource_id", "table_id", "workflow_id", "chat"}
)
"""Ids that mean something only inside one Dawkeep."""
TEXTS = ("instructions", "message")
"""Settings of a model step that get a file of their own."""


@dataclass
class FlowFiles:
    """What the steps of one workflow contribute, by path."""

    prompts: dict[str, str] = field(default_factory=dict)
    schemas: dict[str, str] = field(default_factory=dict)


def without_secrets(value: Any, names: Mapping[str, str]) -> Any:
    """Settings without anything that opens a door. Ids become the names in `names`, or a hint that one was chosen.

    A key typed straight into a prompt cannot be recognized; the preview is there for that."""
    if isinstance(value, str):
        cleaned = _BEARER.sub(rf"\1 {REMOVED}", _LOGIN.sub(rf"\1{REMOVED}@", value))
        cleaned = _ADDRESS.sub(lambda found: _IN_PATH.sub(REMOVED, found[0]), cleaned)
        return names.get(value, _IN_ADDRESS.sub(rf"\1{REMOVED}", cleaned))
    if isinstance(value, list):
        return [without_secrets(item, names) for item in value]
    if not isinstance(value, Mapping):
        return value
    clean: dict[str, Any] = {}
    for key, child in value.items():
        if _is_private(key) and not isinstance(child, int | float | bool | None):
            clean[key] = REMOVED
        elif key == "headers" and isinstance(child, Mapping):
            clean[key] = {k: v if k.lower() in _OPEN_HEADERS else REMOVED for k, v in child.items()}
        elif key in _IDS and isinstance(child, str) and child and not child.startswith("{{"):
            clean[key] = names.get(child, "[chosen in Dawkeep]")
        else:
            clean[key] = without_secrets(child, names)
    # A pair such as {"name": "Authorization", "value": "…"}.
    if isinstance(value.get("name"), str) and "value" in clean and _is_private(value["name"]):
        clean["value"] = REMOVED
    return clean


def _is_private(name: str) -> bool:
    return name not in _NO_SECRET and bool(_PRIVATE.search(name.replace("-", "_")))


def as_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def fenced(text: str, language: str = "") -> str:
    """A code block that the text itself cannot close."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{text}\n{fence}"


def cell(text: str) -> str:
    """Text for one cell of a table, or one line."""
    return " ".join(text.split()).replace("\\", "\\\\").replace("|", "\\|")


def diagram(graph: Graph) -> str:
    """A Mermaid flowchart. Steps inside a container are drawn in a box."""
    lines = ["flowchart TD"]
    for node in graph.nodes:
        if node.parent is None and not _inside(graph, node.key):
            lines.append(f"  {node.key}{_shape(node)}")
        elif node.parent is None:
            lines.append(f'  subgraph {node.key}["{_label(node)}"]')
            lines += [f"    {inner.key}{_shape(inner)}" for inner in _inside(graph, node.key)]
            lines.append("  end")
    for edge in graph.edges:
        label = "" if edge.handle == "out" else f"|{_plain(edge.handle)}|"
        lines.append(f"  {edge.source} -->{label} {edge.target}")
    return "\n".join(lines)


def steps(graph: Graph, names: Mapping[str, str], folder: str, files: FlowFiles) -> str:
    """Every step in the order it can run, with where it goes next. Prompts and schemas go to `files`."""
    parts = [_step(graph, node, names, folder, files) for node in _in_order(graph)]
    return "\n\n".join(parts)


def _in_order(graph: Graph) -> Iterator[Node]:
    for key in sorted_keys(graph):
        node = graph.by_key[key]
        if node.parent is None:
            yield node
            inner = {child.key for child in _inside(graph, key)}
            yield from (graph.by_key[name] for name in sorted_keys(graph) if name in inner)


def _step(graph: Graph, node: Node, names: Mapping[str, str], folder: str, files: FlowFiles) -> str:
    settings = dict(without_secrets(node.settings, names))
    lines = [f"### {cell(node.title or node.key)}", "", f"`{node.key}`, type `{node.type}`. {STEP_NOTES[node.type]}"]
    if node.disabled:
        lines += ["", "**Turned off:** it passes its input on."]
    if node.parent:
        lines += ["", f"Runs inside `{node.parent}`."]
    if node.type in {NodeType.LLM, NodeType.AGENT}:
        texts = {name: str(settings.pop(name)) for name in TEXTS if settings.get(name)}
        path = f"prompts/{folder}{node.key}.md"
        files.prompts[path] = "\n\n".join(f"# {name.capitalize()}\n\n{text}" for name, text in texts.items()) + "\n"
        lines += ["", f"- Prompt: `{path}`"]
        schema = (settings.get("structured") or {}).get("output_schema")
        if schema:
            shape = f"schemas/{folder}{node.key}.json"
            files.schemas[shape] = as_json(schema) + "\n"
            settings["structured"] = {k: v for k, v in settings["structured"].items() if k != "output_schema"}
            lines.append(f"- Result: `{shape}`, read as `{{{{{node.key}.structured.…}}}}`")
    lines += ["", *_next(graph, node)]
    kept = {name: value for name, value in settings.items() if value not in (None, "", [], {}) and name != "on_error"}
    if kept:
        lines += ["", "Settings:", "", fenced(as_json(kept), "json")]
    return "\n".join(lines)


def _next(graph: Graph, node: Node) -> list[str]:
    going = [
        f"- {'Then' if edge.handle == 'out' else f'On `{edge.handle}`'}: `{edge.target}`"
        for edge in graph.outgoing(node.key)
    ]
    retries = node.settings.get("retry") or 0
    after = "goes on at `error`" if node.settings.get("on_error") == "branch" else "ends the run as failed"
    tried = f"is tried {retries} more time{'s' if retries != 1 else ''}, then " if retries else ""
    return [*(going or ["- Nothing follows."]), f"- A failure {tried}{after}."]


def _inside(graph: Graph, key: str) -> list[Node]:
    return [node for node in graph.nodes if node.parent == key]


def _shape(node: Node) -> str:
    label = _label(node)
    if node.type in {NodeType.SWITCH, NodeType.CONDITION}:
        return f'{{"{label}"}}'
    return f'[("{label}")]' if node.type is NodeType.KNOWLEDGE else f'["{label}"]'


def _label(node: Node) -> str:
    return _plain(node.title or node.key)


def _plain(text: str) -> str:
    """Without what Mermaid reads as syntax."""
    return re.sub(r"[\"\[\]{}()|<>`#;]", " ", " ".join(text.split())).strip() or "step"
