"""Checks that need no judge: a rule passes or fails an answer, for free and the same way every time (specs EV-02 and
EV-03)."""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from unicodedata import normalize

from jsonschema import Draft202012Validator

from domain.workflows.collections import CollectionError
from domain.workflows.structured import check_schema
from enums.evaluation import CheckKind
from services.evaluation.run_contracts import (
    Check,
    CheckResult,
    Expectations,
    InvalidEvaluationError,
)

MAX_CHECKS = 10
MAX_CHECK_TEXT = 500
MAX_DETAIL = 300


@dataclass(frozen=True, slots=True)
class Subject:
    """What the checks look at. `answer` is None for a variant that only searches."""

    answer: str | None
    expected_answer: str | None
    expectations: Expectations
    documents: Sequence[str]
    steps: Mapping[str, str | None]
    """Values of workflow steps by `step.path`; None for a step that did not run. One the variant lacks is missing."""
    seconds: float
    tokens: int


type Outcome = tuple[bool, str] | None
"""Whether it passed, and what to show about it. None when this answer cannot be checked."""


def run_checks(checks: Sequence[Check], subject: Subject) -> tuple[CheckResult, ...]:
    """Results in the order of `checks`, without those that do not apply."""
    results = []
    for index, check in enumerate(checks):
        if (outcome := RULES[check.kind](check, subject)) is not None:
            results.append(CheckResult(index, outcome[0], outcome[1][:MAX_DETAIL]))
    return tuple(results)


def checked_checks(wanted: Sequence[Check]) -> tuple[Check, ...]:
    """Raises `InvalidEvaluationError` for a check without its setting, one written twice, or too many."""
    if len(wanted) > MAX_CHECKS:
        raise InvalidEvaluationError(f"Choose at most {MAX_CHECKS} checks.")
    clean: list[Check] = []
    for check in wanted:
        needed = _setting(check)
        if needed in clean:
            raise InvalidEvaluationError("The same check is chosen twice.")
        clean.append(needed)
    return tuple(clean)


def _setting(check: Check) -> Check:
    """The check with only what its kind uses."""
    match check.kind:
        case CheckKind.CONTAINS | CheckKind.NOT_CONTAINS:
            text = (check.text or "").replace("\x00", "").strip()
            if not 1 <= len(text) <= MAX_CHECK_TEXT:
                raise InvalidEvaluationError(f"Write the text to look for, at most {MAX_CHECK_TEXT} characters.")
            return Check(check.kind, text=text)
        case CheckKind.MAX_SECONDS | CheckKind.MAX_TOKENS:
            if check.number is None or not 0 < check.number <= 1_000_000_000:
                raise InvalidEvaluationError("Write a limit above 0.")
            return Check(check.kind, number=check.number)
        case CheckKind.JSON:
            if check.schema is not None:
                try:
                    check_schema(dict(check.schema))
                except CollectionError as error:
                    raise InvalidEvaluationError(f"This JSON Schema is not supported: {error}.") from error
            return Check(check.kind, schema=check.schema)
        case CheckKind.STEP_GIVES:
            step, path = (check.step or "").strip(), (check.path or "").strip().strip(".")
            if not step or not path or len(path) > MAX_CHECK_TEXT:
                raise InvalidEvaluationError("Choose the step and which of its values to look at.")
            return Check(check.kind, step=step, path=path)
        case _:
            return Check(check.kind)


def plain(text: str) -> str:
    """For comparing texts: the same letters however they are encoded, without case, one space for any run."""
    return " ".join(normalize("NFC", text).casefold().split())


def _document(name: str) -> str:
    """A document's name without its file type, which people leave out."""
    stem, dot, kind = name.rpartition(".")
    return plain(stem if dot and stem and len(kind) <= 5 and kind.isalnum() else name)


def _must_contain(check: Check, subject: Subject) -> Outcome:  # noqa: ARG001 - the same signature for every rule
    wanted = subject.expectations.must_contain
    if subject.answer is None or not wanted:
        return None
    said = plain(subject.answer)
    missing = [text for text in wanted if plain(text) not in said]
    return not missing, "; ".join(missing)


def _contains(check: Check, subject: Subject) -> Outcome:
    if subject.answer is None:
        return None
    return plain(check.text or "") in plain(subject.answer), ""


def _not_contains(check: Check, subject: Subject) -> Outcome:
    if subject.answer is None:
        return None
    return plain(check.text or "") not in plain(subject.answer), ""


def _equals_expected(check: Check, subject: Subject) -> Outcome:  # noqa: ARG001
    if subject.answer is None or not subject.expected_answer:
        return None
    return plain(subject.answer) == plain(subject.expected_answer), ""


def _json(check: Check, subject: Subject) -> Outcome:
    if subject.answer is None:
        return None
    try:
        value: Any = json.loads(subject.answer)
    except (ValueError, RecursionError) as error:
        return False, str(error)
    if check.schema is None:
        return True, ""
    problem = next(Draft202012Validator(dict(check.schema)).iter_errors(value), None)
    return problem is None, "" if problem is None else f"{problem.json_path}: {problem.message}"


def _max_seconds(check: Check, subject: Subject) -> Outcome:
    return subject.seconds <= (check.number or 0), f"{subject.seconds:.1f}"


def _max_tokens(check: Check, subject: Subject) -> Outcome:
    if subject.answer is None:
        return None
    return subject.tokens <= (check.number or 0), str(subject.tokens)


def _found_documents(check: Check, subject: Subject) -> Outcome:  # noqa: ARG001
    wanted = subject.expectations.documents
    if not wanted:
        return None
    found = {_document(name) for name in subject.documents}
    missing = [name for name in wanted if _document(name) not in found]
    return not missing, "; ".join(missing)


def _step_gives(check: Check, subject: Subject) -> Outcome:
    key, label = f"{check.step}.{check.path}", subject.expectations.label
    if label is None or key not in subject.steps:
        return None
    given = subject.steps[key]
    return given is not None and plain(given) == plain(label), given or ""


RULES: Mapping[CheckKind, Callable[[Check, Subject], Outcome]] = {
    CheckKind.MUST_CONTAIN: _must_contain,
    CheckKind.CONTAINS: _contains,
    CheckKind.NOT_CONTAINS: _not_contains,
    CheckKind.EQUALS_EXPECTED: _equals_expected,
    CheckKind.JSON: _json,
    CheckKind.MAX_SECONDS: _max_seconds,
    CheckKind.MAX_TOKENS: _max_tokens,
    CheckKind.FOUND_DOCUMENTS: _found_documents,
    CheckKind.STEP_GIVES: _step_gives,
}
