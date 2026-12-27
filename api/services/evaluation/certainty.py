"""Whether a difference between two variants is clear or could be chance (spec EV-04).

Computed once, by the worker, when an evaluation has all its answers. Questions are the unit: repeated answers to one
question are averaged first, because they do not tell anything new about other questions.
"""

from collections.abc import Iterator, Sequence
from typing import Protocol

from enums.evaluation import Compared
from services.evaluation.run_contracts import Certainty, Evaluation, StoredAnswer
from services.evaluation.summary import criteria_keys, pairs_with_first, passes, scores

MIN_QUESTIONS = 6
"""With fewer, even a win on every question happens by chance too often: 1 in 16 for five."""
CHANCE = 0.05


class Statistics(Protocol):
    def mean_interval(self, differences: Sequence[float]) -> tuple[float, float]:
        """The 95% interval of the mean. At least two values."""
        ...

    def sign_test(self, better: int, worse: int) -> float:
        """How likely a split at least this uneven is when neither side is better. At least one question."""
        ...


def certainties(evaluation: Evaluation, answers: Sequence[StoredAnswer], tests: Statistics) -> tuple[Certainty, ...]:
    return tuple(_all(evaluation, answers, tests))


def _all(evaluation: Evaluation, answers: Sequence[StoredAnswer], tests: Statistics) -> Iterator[Certainty]:
    for variant in range(1, len(evaluation.variants)):
        for metric in evaluation.metrics:
            pairs = pairs_with_first(scores(answers, metric), variant)
            yield _of_scores(variant, metric.value, [this - first for first, this in pairs], tests)
        for key in criteria_keys(answers, len(evaluation.criteria)):
            pairs = pairs_with_first(passes(answers, Compared.CRITERION, key), variant)
            yield _of_passes(variant, Compared.CRITERION, key, pairs, tests)
        for key in range(len(evaluation.checks)):
            pairs = pairs_with_first(passes(answers, Compared.CHECK, key), variant)
            yield _of_passes(variant, Compared.CHECK, key, pairs, tests)


def _of_scores(variant: int, metric: str, differences: Sequence[float], tests: Statistics) -> Certainty:
    if len(differences) < MIN_QUESTIONS:
        return Certainty(variant, Compared.METRIC, metric, clear=False)
    low, high = tests.mean_interval(differences)
    return Certainty(variant, Compared.METRIC, metric, clear=low > 0 or high < 0, low=low, high=high)


def _of_passes(
    variant: int, of: Compared, key: int | None, pairs: Sequence[tuple[float, float]], tests: Statistics
) -> Certainty:
    better, worse = sum(this > first for first, this in pairs), sum(this < first for first, this in pairs)
    clear = len(pairs) >= MIN_QUESTIONS and better + worse > 0 and tests.sign_test(better, worse) < CHANCE
    return Certainty(variant, of, key, clear=clear)
