"""Run data transforms. Only declared collection fields may carry existing lineage."""

from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from domain.workflows.collections import Binding, CollectionContext, CollectionError, Path
from domain.workflows.joins import compare, merge
from domain.workflows.marks import Mark
from domain.workflows.nodes import REGISTRY
from domain.workflows.rows import Output, Rows, inputs, value
from domain.workflows.structured import checked_json, checked_value
from domain.workflows.transform_nodes import (
    TRANSFORM_NODES,
    Aggregate,
    Code,
    CodeProgram,
    Compare,
    Dedupe,
    Edit,
    Limit,
    Merge,
    Pair,
    Project,
    Single,
    Sort,
    Summary,
)
from domain.workflows.transforms import dedupe, edit, keep_newer, project, sort, summarize
from domain.workflows.values import VariableMissingError, resolve
from domain.workflows.variables import REFERENCE
from services.workflows.resources import WorkflowResources
from services.workflows.run_contracts import CodeRun, NodeFailedError, NodeResult
from services.workflows.step_contracts import Step, StepTools


def source_rows(
    step: Step, binding: Binding, ctx: CollectionContext, scope: Mapping[str, Any] | None = None, *, one: bool = False
) -> Rows:
    """The items `binding` names. With `one`, a single object counts as one item."""
    source = step.graph.by_key.get(binding.node_key) if step.graph else None
    linked = step.linked
    if source:
        linked = len(binding.path) == 1 and binding.path[0] in REGISTRY[source.type, source.version].collection_fields
    raw = binding.resolve(step.scope if scope is None else scope)
    return inputs([raw] if one and isinstance(raw, dict) else raw, binding, ctx, linked)


def _port(step: Step, port: str, path: Path, context: CollectionContext) -> Rows:
    if port not in step.ports:
        return []
    edge = next((e for e in step.graph.incoming(step.node_key) if e.target_port == port), None) if step.graph else None
    binding = Binding(node_key=edge.source if edge else port, port=edge.handle if edge else "out", path=path)
    return source_rows(step, binding, context, {binding.node_key: step.ports[port]})


def _join(step: Step, config: Pair, out: Output) -> NodeResult:
    left = _port(step, "a", config.a_path, out.context)
    right = _port(step, "b", config.b_path, out.context)
    received = len(left) + len(right)
    ports = {}
    extra: dict[str, Any] = {}
    if isinstance(config, Compare):
        groups = compare(config, left, right, out)
        extra.update(groups)
        ports = {key: {"items": rows, "count": len(rows), "received": received} for key, rows in groups.items()}
    elif isinstance(config, Merge):
        extra.update(merge(config, left, right, out))
    data = {"items": out.rows, "received": received, "count": len(out.rows), **extra}
    out.context.check([data, ports])
    return NodeResult(data, "out", ports=ports)


def _code(step: Step, deps: StepTools, config: Code, rows: Rows, out: Output) -> None:
    if not rows:
        return
    batches = [[row] for row in rows] if config.mode == "item" else [rows]
    for i, group in enumerate(batches):
        data = [row["json"] for row in group]
        # Only JSON-derived Python literals are inserted. No code runs in this process.
        source = f"data = {ascii(data[0] if config.mode == 'item' else data)}\n{config.code}"
        key = f"workflow:{step.run_id}:{step.key}:{step.attempt}:{i}"
        try:
            result = deps.tools.call(step.workspace_id, step.run_id, "run_code", {"code": source}, key)
        except NodeFailedError as error:
            if error.code in {"tool_not_found", "tool_unavailable"}:
                raise NodeFailedError("sandbox_unavailable") from error
            raise
        try:
            parsed = checked_json(result.removeprefix("stdout:\n").removeprefix("result:\n"), config.output_schema)
        except CollectionError as error:
            raise NodeFailedError("output_type_mismatch", f"Item {i + 1}: {error}") from error
        out.emit(parsed, group)


def _program(step: Step, deps: StepTools, config: CodeProgram, rows: Rows, out: Output) -> str:
    """Runs the code once and stores the items it gives back. Returns what it printed."""
    if not rows:
        return ""
    if not deps.code:
        raise NodeFailedError("sandbox_unavailable")
    each = config.mode == "item"
    data = [row["json"] for row in rows]
    given = {name: _input(step, text) for name, text in config.inputs.items()}
    out.context.check([data, given])
    key = f"workflow:{step.run_id}:{step.key}:{step.attempt}"
    answer = deps.code.run(step.workspace_id, step.run_id, CodeRun(config.code, data, given, each), key)
    try:
        items = answer.values if each else _items(answer.values[0])
        for i, value in enumerate(items):
            if value is None and each:
                continue
            if not isinstance(value, dict):
                raise CollectionError("item_type_mismatch", f"Item {i + 1}: expected object, received {_kind(value)}")
            if config.output_schema is not None:
                checked_value(value, config.output_schema, f"Item {i + 1}: ")
            out.emit(value, [rows[i]] if each else _parents(rows, i, len(items)))
    except CollectionError as error:
        if error.code == "payload_limit_exceeded":
            raise
        raise NodeFailedError("output_type_mismatch", _with_printed(str(error), answer.printed)) from error
    return answer.printed


def _items(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _parents(rows: Rows, index: int, count: int) -> Rows:
    """Which items an item came from, as far as the counts can tell. Naming every source on every item would grow
    with their product."""
    if count == 1:
        return rows
    return [rows[index]] if count == len(rows) else []


def _input(step: Step, text: str) -> Any:
    """The value of an input. A step's items arrive as plain objects, the way `data` does."""
    try:
        value = resolve(text, step.scope)
    except VariableMissingError as error:
        raise NodeFailedError("variable_missing", f"{{{{{error.reference}}}}} has no value.") from error
    match = REFERENCE.fullmatch(text.strip())
    node = step.graph.by_key.get(match.group(1)) if match and step.graph else None
    if match is None or node is None or not isinstance(value, list):
        return value
    linked = match.group(2).strip(".") in REGISTRY[node.type, node.version].collection_fields
    return [row["json"] for row in value] if linked else value


def _kind(value: Any) -> str:
    return "nothing" if value is None else "list" if isinstance(value, list) else type(value).__name__


def _with_printed(message: str, printed: str) -> str:
    return f"{message}\n\nPrinted:\n{printed.rstrip()}" if printed.strip() else message


def _single(step: Step, deps: StepTools, config: Single, rows: Rows, out: Output) -> dict[str, Any]:
    def store() -> WorkflowResources:
        if not deps.resources:
            raise NodeFailedError("resources_unavailable")
        return deps.resources

    def claim(key: str) -> bool:
        return store().claim(step.workspace_id, step.run_id, step.node_key, key)

    def newer(marks: list[Mark]) -> list[bool]:
        assert isinstance(config, Dedupe)
        return store().newer(step.workspace_id, step.run_id, step.node_key, config.mode, marks)

    if isinstance(config, Dedupe):
        if config.by_mark:
            return {"discarded": keep_newer(config, rows, out, newer)}
        return {"discarded": dedupe(config, rows, out, claim)}
    if isinstance(config, Code):
        _code(step, deps, config, rows, out)
    elif isinstance(config, CodeProgram):
        return {"printed": _program(step, deps, config, rows, out)}
    else:
        _pure(step, config, rows, out)
    return {}


def _pure(step: Step, config: Single, rows: Rows, out: Output) -> None:
    if isinstance(config, Limit):
        out.rows = rows[-config.limit :] if config.last and config.limit else rows[: config.limit]
    elif isinstance(config, Sort):
        out.rows = sort(config, rows)
    elif isinstance(config, Edit):
        edit(config, rows, out)
    elif isinstance(config, Aggregate):
        out.emit({config.target: [value(row, config.path, i) for i, row in enumerate(rows)]}, rows)
    elif isinstance(config, Summary):
        summarize(config, rows, out)
    elif isinstance(config, Project):
        project(step.kind, config, rows, out)


def transform(step: Step, deps: StepTools) -> NodeResult:
    ctx = CollectionContext(str(step.run_id), deps.limits.max_body_bytes)
    out = Output(ctx, step.node_key)
    model = REGISTRY[step.kind, step.version].settings_model
    assert model is not None
    try:
        config = model.model_validate(step.settings)
        if isinstance(config, Pair):
            return _join(step, config, out)
        assert isinstance(config, Single)
        rows = source_rows(step, config.source, ctx, one=isinstance(config, CodeProgram))
        extra = _single(step, deps, config, rows, out)
        outputs = {"items": out.rows, "count": len(out.rows), "received": len(rows), **extra}
        ctx.check(outputs)
        return NodeResult(outputs, "out")
    except ValidationError as error:
        key = error.errors()[0]["loc"]
        raise NodeFailedError("invalid_limit" if key == ("limit",) else "setting_invalid") from error
    except CollectionError as error:
        raise NodeFailedError(error.code, str(error)) from error
    except (ValueError, OverflowError, RecursionError) as error:
        raise NodeFailedError("invalid_value") from error


TRANSFORM_RUNNERS = {(definition.kind, definition.version): transform for definition in TRANSFORM_NODES}
