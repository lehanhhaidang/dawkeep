"""What each step of an approach gave for one case, in a form that can be kept and compared (spec EV-06, 3.2)."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from unicodedata import normalize

from enums.evaluation import PartProblem

ANSWER = "$answer"
"""The last part of every answer. No step can have this key."""
TOOLS = "$tools"
MAX_VALUE = 8_000
FREE_TEXT = 80
"""Text longer than this is written anew each time, so a difference says nothing."""
CHANGES_ALWAYS = frozenset({"run_id", "chat_run_id", "resumed_at", "message_ids", "sources", "attempts"})
"""Outputs that differ in every run, whatever the step did."""


@dataclass(frozen=True, slots=True)
class Part:
    key: str
    name: str
    kind: str
    """A workflow step's type; `tools` and `answer` otherwise."""
    digest: str
    """Of the whole value, for comparing."""
    value: str = ""
    """For people, cut to `MAX_VALUE`. Empty when only the facts were loaded."""
    problem: PartProblem | None = None
    known: bool | None = None
    """Whether a person called the same result of this case good or wrong before; None when nobody did."""
    free: bool = False
    """Free text, which differs every time it is written."""


def part(key: str, name: str, kind: str, value: Any, problem: PartProblem | None = None) -> Part:
    text = value.strip() if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
    if problem is None and value in (None, "", [], {}):
        problem = PartProblem.EMPTY
    free = isinstance(value, str) and len(text) > FREE_TEXT
    return Part(key, name, kind, _digest(value), text[:MAX_VALUE], problem, free=free)


def step_value(outputs: Mapping[str, Any]) -> Any:
    """What a workflow step gave, without what changes in every run. A result with a fixed shape stands for the text it
    was read from, and a single output for itself."""
    if passages := outputs.get("passages"):
        return [{"document": p.get("document"), "text": p.get("text")} for p in passages]
    kept = {name: value for name, value in outputs.items() if name not in CHANGES_ALWAYS}
    for shaped in ("structured", "json"):
        if kept.get(shaped) is not None:
            return kept[shaped]
    return next(iter(kept.values())) if len(kept) == 1 else kept


def _digest(value: Any) -> str:
    """Equal for texts that differ only in spacing or in how letters are encoded, and for objects in another order."""
    if isinstance(value, str):
        plain = " ".join(normalize("NFC", value).split())
    else:
        plain = normalize("NFC", json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return sha256(plain.encode()).hexdigest()


def answer_part(parts: Sequence[Part]) -> Part | None:
    return next((item for item in parts if item.key == ANSWER), None)
