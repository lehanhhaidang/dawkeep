"""Rules that pass or fail an answer without a judge (specs EV-02 and EV-03)."""

from dataclasses import replace
from typing import Any
from unicodedata import normalize

import pytest

from enums.evaluation import CheckKind
from services.evaluation.checks import RULES, Subject, checked_checks, run_checks
from services.evaluation.run_contracts import Check, Expectations, InvalidEvaluationError

SUBJECT = Subject(
    answer="Theo ĐIỀU  301, tối đa 8%.",
    expected_answer="theo điều 301, tối đa 8%.",
    expectations=Expectations(("Điều 301", "8%"), ("Luật Thương mại",), "luat"),
    documents=("Luật Thương mại.pdf", "Hợp đồng.docx"),
    steps={"classify.structured.kind": "Luat"},
    seconds=2.5,
    tokens=300,
)


def outcome(check: Check, **changes: Any) -> tuple[bool, str] | None:
    results = run_checks([check], replace(SUBJECT, **changes))
    return (results[0].passed, results[0].detail) if results else None


STEP = Check(CheckKind.STEP_GIVES, step="classify", path="structured.kind")
SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}


@pytest.mark.parametrize(
    ("check", "changes", "expected"),
    [
        (Check(CheckKind.MUST_CONTAIN), {}, (True, "")),
        (Check(CheckKind.MUST_CONTAIN), {"answer": normalize("NFD", "điều 301 và 8%")}, (True, "")),
        (Check(CheckKind.MUST_CONTAIN), {"answer": "Theo điều 301."}, (False, "8%")),
        (Check(CheckKind.MUST_CONTAIN), {"expectations": Expectations()}, None),
        (Check(CheckKind.CONTAINS, text="tối ĐA"), {}, (True, "")),
        (Check(CheckKind.CONTAINS, text="12%"), {}, (False, "")),
        (Check(CheckKind.NOT_CONTAINS, text="12%"), {}, (True, "")),
        (Check(CheckKind.EQUALS_EXPECTED), {}, (True, "")),
        (Check(CheckKind.EQUALS_EXPECTED), {"answer": "8%"}, (False, "")),
        (Check(CheckKind.EQUALS_EXPECTED), {"expected_answer": None}, None),
        (Check(CheckKind.JSON), {"answer": '{"n": 1}'}, (True, "")),
        (Check(CheckKind.JSON, schema=SCHEMA), {"answer": '{"n": 1}'}, (True, "")),
        (Check(CheckKind.JSON, schema=SCHEMA), {"answer": '{"n": "1"}'}, (False, "$.n: '1' is not of type 'integer'")),
        (Check(CheckKind.MAX_SECONDS, number=2.5), {}, (True, "2.5")),
        (Check(CheckKind.MAX_SECONDS, number=2), {}, (False, "2.5")),
        (Check(CheckKind.MAX_TOKENS, number=299), {}, (False, "300")),
        (Check(CheckKind.FOUND_DOCUMENTS), {}, (True, "")),
        (Check(CheckKind.FOUND_DOCUMENTS), {"documents": ()}, (False, "Luật Thương mại")),
        (Check(CheckKind.FOUND_DOCUMENTS), {"expectations": Expectations()}, None),
        (STEP, {}, (True, "Luat")),
        (STEP, {"steps": {"classify.structured.kind": "tai_lieu"}}, (False, "tai_lieu")),
        (STEP, {"steps": {"classify.structured.kind": None}}, (False, "")),
        (STEP, {"steps": {}}, None),
    ],
)
def test_a_rule(check: Check, changes: dict[str, Any], expected: tuple[bool, str] | None) -> None:
    assert outcome(check, **changes) == expected


def test_text_that_is_no_json_says_so() -> None:
    found = outcome(Check(CheckKind.JSON))
    assert found is not None
    assert not found[0]
    assert "Expecting value" in found[1]


def test_a_search_alone_is_only_checked_on_what_it_found() -> None:
    applied = [kind for kind in RULES if outcome(replace(STEP, kind=kind, text="x", number=9), answer=None) is not None]
    assert applied == [CheckKind.MAX_SECONDS, CheckKind.FOUND_DOCUMENTS, CheckKind.STEP_GIVES]


def test_a_check_keeps_only_what_its_kind_uses() -> None:
    wanted = Check(CheckKind.CONTAINS, text=" 8% ", number=3, step="x")
    assert checked_checks([wanted]) == (Check(CheckKind.CONTAINS, text="8%"),)


@pytest.mark.parametrize(
    "wanted",
    [
        [Check(CheckKind.CONTAINS, text=" ")],
        [Check(CheckKind.MAX_SECONDS)],
        [Check(CheckKind.MAX_TOKENS, number=0)],
        [Check(CheckKind.JSON, schema={"type": "object", "patternProperties": {"(a+)+$": {}}})],
        [Check(CheckKind.STEP_GIVES, step="a")],
        [Check(CheckKind.JSON), Check(CheckKind.JSON)],
        [Check(CheckKind.CONTAINS, text=str(n)) for n in range(11)],
    ],
)
def test_checks_that_are_refused(wanted: list[Check]) -> None:
    with pytest.raises(InvalidEvaluationError):
        checked_checks(wanted)
