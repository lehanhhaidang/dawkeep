"""What a question expects, as it is stored in a JSON column."""

from collections.abc import Mapping
from typing import Any

from services.evaluation.run_contracts import Expectations


def expectations_json(wanted: Expectations) -> dict[str, Any]:
    found = {"must_contain": [*wanted.must_contain], "documents": [*wanted.documents], "label": wanted.label}
    return {name: value for name, value in found.items() if value}


def expectations_of(stored: Mapping[str, Any]) -> Expectations:
    return Expectations(tuple(stored.get("must_contain", ())), tuple(stored.get("documents", ())), stored.get("label"))
