"""Whether an answer is good, wrong, or needs a person, and at which step it went wrong (spec EV-06, 3.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from enums.evaluation import CheckKind, OutcomeBy, OutcomeState, PartProblem
from services.evaluation.parts import ANSWER, Part, answer_part
from services.evaluation.run_contracts import AnswerResult, Check, Outcome

SEARCHES = "knowledge"
NOT_SCORED = "scoring_failed"
"""The judge failed, not the approach."""
LIMITS = frozenset({CheckKind.MAX_SECONDS, CheckKind.MAX_TOKENS})
"""Passing these does not show that an answer is right."""

type Known = Mapping[tuple[str, str], bool]
"""What a person said about the results of one case: by step and digest, good or wrong."""


@dataclass(frozen=True, slots=True)
class Mark:
    """What a person said about one answer."""

    good: bool
    step: str | None = None
    """Where a wrong one began to go wrong; None when they are not sure."""


def with_known(parts: Sequence[Part], known: Known) -> tuple[Part, ...]:
    return tuple(replace(item, known=known.get((item.key, item.digest))) for item in parts)


def decide(result: AnswerResult, checks: Sequence[Check]) -> Outcome:
    """`result.parts` already say what is known about them."""
    parts = result.parts
    if result.error_code == NOT_SCORED:
        return Outcome(OutcomeState.REVIEW)
    if result.error_code is not None:
        failed = next((p.key for p in parts if p.problem is PartProblem.FAILED), ANSWER)
        return Outcome(OutcomeState.WRONG, OutcomeBy.ERROR, failed, result.error_code)
    answer = answer_part(parts)
    if answer is not None and answer.known:
        return Outcome(OutcomeState.GOOD, OutcomeBy.KNOWN)
    if wrong := next((p.key for p in parts if p.known is False), None):
        return Outcome(OutcomeState.WRONG, OutcomeBy.KNOWN, wrong)
    return _by_rules(result, checks) or Outcome(OutcomeState.REVIEW)


def _by_rules(result: AnswerResult, checks: Sequence[Check]) -> Outcome | None:
    """None when nothing was chosen that could decide."""
    verdicts = [v for v in result.verdicts if v.passed is not None]
    if failed := next((c for c in result.checks if not c.passed), None):
        return Outcome(OutcomeState.WRONG, OutcomeBy.RULES, _step_of(checks[failed.check], result.parts), failed.detail)
    if refused := next((v for v in verdicts if not v.passed), None):
        return Outcome(OutcomeState.WRONG, OutcomeBy.RULES, ANSWER, refused.reason)
    if verdicts or any(checks[c.check].kind not in LIMITS for c in result.checks):
        return Outcome(OutcomeState.GOOD, OutcomeBy.RULES)
    return None


def _step_of(check: Check, parts: Sequence[Part]) -> str:
    """The step a failed check is about; the answer when it names none that ran."""
    if check.kind is CheckKind.STEP_GIVES and any(p.key == check.step for p in parts):
        return check.step or ANSWER
    if check.kind is CheckKind.FOUND_DOCUMENTS:
        return next((p.key for p in parts if p.kind == SEARCHES), ANSWER)
    return ANSWER


def learned(parts: Sequence[Part], mark: Mark) -> dict[tuple[str, str], bool]:
    """What a person's mark says about the results of a case. A step that failed is never remembered as good."""
    fine = [p for p in parts if p.problem is not PartProblem.FAILED]
    if mark.good:
        return {(p.key, p.digest): True for p in fine}
    if mark.step is None:
        return {(p.key, p.digest): False for p in parts if p.key == ANSWER}
    keys = [p.key for p in parts]
    before = set(keys[: keys.index(mark.step)])
    found = {(p.key, p.digest): True for p in fine if p.key in before}
    return found | {(p.key, p.digest): False for p in parts if p.key == mark.step}


def marked(mark: Mark) -> Outcome:
    state = OutcomeState.GOOD if mark.good else OutcomeState.WRONG
    return Outcome(state, OutcomeBy.PERSON, None if mark.good else mark.step)
