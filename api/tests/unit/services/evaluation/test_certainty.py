"""Whether a difference is clear or could be chance, and what repeats say (spec EV-04)."""

from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from adapters.evaluation.statistics import ScipyStatistics
from enums.evaluation import AnswerStatus, Compared, MetricName
from services.evaluation.certainty import certainties
from services.evaluation.contracts import Verdict
from services.evaluation.run_contracts import AnswerId, AnswerResult, Certainty, CheckResult, StoredAnswer
from services.evaluation.summary import EvaluationSummary, summarize

METRIC = MetricName.FAITHFULNESS


def answer(position: int, variant: int, repeat: int = 1, **result: Any) -> StoredAnswer:
    return StoredAnswer(
        AnswerId(uuid4()), position, variant, "", None, AnswerStatus.DONE, AnswerResult(**result), repeat=repeat
    )


def evaluation(**changes: Any) -> Any:
    kept = {"metrics": (), "criteria": (), "checks": (), "variants": (None, None), "certainty": ()}
    return SimpleNamespace(**kept | changes)


def by_check(first: Sequence[bool], second: Sequence[bool]) -> list[StoredAnswer]:
    return [
        answer(position, variant, checks=(CheckResult(0, passed),))
        for variant, passes in enumerate((first, second))
        for position, passed in enumerate(passes, start=1)
    ]


def clear(answers: Sequence[StoredAnswer], **changes: Any) -> list[Certainty]:
    return list(certainties(evaluation(**changes), answers, ScipyStatistics()))


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ([False] * 5, [True] * 5, False),  # Too few questions, even with a win on each.
        ([False] * 6, [True] * 6, True),
        ([False] * 4 + [True], [True] * 4 + [False], False),  # Example 10
        ([False] * 18 + [True, True], [True] * 18 + [False, True], True),  # Example 11
        ([True] * 20, [True] * 20, False),
    ],
)
def test_passes_are_clear_only_when_chance_is_unlikely(first: list[bool], second: list[bool], expected: bool) -> None:
    [found] = clear(by_check(first, second), checks=("one",))
    assert (found.of, found.key, found.clear) == (Compared.CHECK, 0, expected)


def test_a_score_is_clear_when_its_interval_leaves_out_zero() -> None:
    def answers(gains: Sequence[float]) -> list[StoredAnswer]:
        pairs = [(p, v, 0.4 + v * gain) for p, gain in enumerate(gains, start=1) for v in (0, 1)]
        return [answer(p, v, scores={METRIC: value}) for p, v, value in pairs]

    [steady] = clear(answers([0.2, 0.3, 0.25, 0.3, 0.2, 0.28, 0.22]), metrics=(METRIC,))
    [mixed] = clear(answers([0.3, -0.3, 0.2, -0.1, 0.05, -0.2, 0.1]), metrics=(METRIC,))
    [equal] = clear(answers([0.0] * 7), metrics=(METRIC,))
    assert steady.low is not None
    assert steady.high is not None
    assert 0.2 <= steady.low < steady.high <= 0.3
    assert (steady.clear, mixed.clear, equal.clear) == (True, False, False)
    assert clear(answers([0.3, 0.1]), metrics=(METRIC,))[0].low is None


def test_criteria_of_single_questions_are_compared_too() -> None:
    verdicts = [answer(p, v, verdicts=(Verdict(None, passed=v == 1),)) for p in range(1, 8) for v in (0, 1)]
    own = [StoredAnswer(a.id, a.position, a.variant, "", None, a.status, a.result, "Polite.") for a in verdicts]
    [found] = clear(own)
    assert (found.of, found.key, found.clear) == (Compared.CRITERION, None, True)


def repeated() -> EvaluationSummary:
    passes = {1: (True, True, False), 2: (True, True, True)}
    answers = [
        answer(position, 0, repeat, checks=(CheckResult(0, passed),), scores={METRIC: 0.5 + 0.1 * passed})
        for position, row in passes.items()
        for repeat, passed in enumerate(row, start=1)
    ]
    # One question was answered twice only: it still weighs as much as the other.
    return summarize(evaluation(checks=("one",), metrics=(METRIC,), variants=(None,)), answers[:5])


def test_repeats_show_how_steady_an_answer_is() -> None:
    """Example 9."""
    [variant] = repeated().variants
    [count], [mean] = variant.checks, variant.means
    assert (count.passed, count.judged, count.steady) == (4, 5, 0.5)
    assert mean.mean == pytest.approx(((0.6 + 0.6 + 0.5) / 3 + 0.6) / 2)
    assert mean.spread == pytest.approx(0.0577 / 2, abs=0.001)


def test_a_question_is_better_when_more_of_its_answers_pass() -> None:
    answers = [
        answer(1, variant, repeat, checks=(CheckResult(0, passed),))
        for variant, row in enumerate(((True, False, False), (True, True, False)))
        for repeat, passed in enumerate(row, start=1)
    ]
    [compared] = summarize(evaluation(checks=("one",)), answers).checks_comparison
    assert (compared.compared, compared.better, compared.worse) == (1, 1, 0)
