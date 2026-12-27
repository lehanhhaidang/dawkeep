"""What an evaluation found: the mean of each metric, how many answers met each criterion, and how each variant did
against the first one, the baseline."""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean, stdev

from enums.evaluation import AnswerStatus, Compared, MetricName
from services.evaluation.run_contracts import Certainty, Evaluation, StoredAnswer

SAME_WITHIN = 0.01
"""Scores closer than this count as the same."""

type ByQuestion = dict[int, dict[int, list[float]]]
"""Values of the repeated answers, by question, then by variant."""


@dataclass(frozen=True, slots=True)
class MetricMean:
    metric: MetricName
    mean: float | None
    """Over the questions, each with the mean of its repeats. None when no answer has this score."""
    scored: int
    """Answers with this score."""
    spread: float | None = None
    """The mean standard deviation between repeats of one question; None without repeats."""


@dataclass(frozen=True, slots=True)
class VerdictCount:
    """How many answers passed a criterion or a check."""

    criterion: int | None
    """Index of the criterion or check; None sums the criteria of single questions."""
    passed: int
    judged: int
    steady: float | None = None
    """The share of questions whose repeats all passed or all failed; None without repeats."""


@dataclass(frozen=True, slots=True)
class VariantSummary:
    means: tuple[MetricMean, ...]
    verdicts: tuple[VerdictCount, ...]
    checks: tuple[VerdictCount, ...]
    answered: int
    failed: int
    input_tokens: int
    output_tokens: int
    mean_latency_ms: int | None


@dataclass(frozen=True, slots=True)
class MetricComparison:
    """A variant against the first, only over questions where both have the score."""

    variant: int
    metric: MetricName
    compared: int
    difference: float | None
    """Mean of this variant minus the first; None when nothing can be compared."""
    better: int
    worse: int
    same: int
    certainty: Certainty | None = None
    """None until every answer was made."""


@dataclass(frozen=True, slots=True)
class VerdictComparison:
    """A variant against the first, only over questions judged for both. With repeats, a question is better when more
    of its answers passed."""

    variant: int
    criterion: int | None
    compared: int
    better: int
    worse: int
    same: int
    certainty: Certainty | None = None


@dataclass(frozen=True, slots=True)
class EvaluationSummary:
    variants: tuple[VariantSummary, ...]
    comparison: tuple[MetricComparison, ...]
    """Every metric of the second variant, then of the third, and so on. Empty for a single variant."""
    criteria_comparison: tuple[VerdictComparison, ...]
    """In the same order. Empty for a single variant."""
    checks_comparison: tuple[VerdictComparison, ...]
    failed_criteria: int
    """Questions where an answer failed a criterion or a check."""


def summarize(evaluation: Evaluation, answers: Sequence[StoredAnswer]) -> EvaluationSummary:
    keys = criteria_keys(answers, len(evaluation.criteria))
    checks = range(len(evaluation.checks))
    others = range(1, len(evaluation.variants))
    known = {(c.variant, c.of, c.key): c for c in evaluation.certainty}
    return EvaluationSummary(
        variants=tuple(
            _variant(answers, index, evaluation.metrics, keys, checks) for index in range(len(evaluation.variants))
        ),
        comparison=tuple(
            _compare(answers, metric, other, known.get((other, Compared.METRIC, metric.value)))
            for other in others
            for metric in evaluation.metrics
        ),
        criteria_comparison=tuple(
            _compare_passes(answers, Compared.CRITERION, key, other, known.get((other, Compared.CRITERION, key)))
            for other in others
            for key in keys
        ),
        checks_comparison=tuple(
            _compare_passes(answers, Compared.CHECK, key, other, known.get((other, Compared.CHECK, key)))
            for other in others
            for key in checks
        ),
        failed_criteria=len({a.position for a in answers if _failed(a)}),
    )


def criteria_keys(answers: Sequence[StoredAnswer], shared: int) -> list[int | None]:
    """The shared criteria by index, then None when questions have their own."""
    return [*range(shared), *([None] if any(a.criterion for a in answers) else [])]


def scores(answers: Sequence[StoredAnswer], metric: MetricName) -> ByQuestion:
    found: ByQuestion = {}
    for answer in answers:
        if answer.result.scores and metric in answer.result.scores:
            _add(found, answer, answer.result.scores[metric])
    return found


def passes(answers: Sequence[StoredAnswer], of: Compared, key: int | None) -> ByQuestion:
    """1 for each answer that passed the criterion or check, 0 for one that did not; others are left out."""
    found: ByQuestion = {}
    for answer in answers:
        result = answer.result
        if of is Compared.CHECK:
            passed = [check.passed for check in result.checks if check.check == key]
        else:
            passed = [v.passed for v in result.verdicts if v.criterion == key and v.passed is not None]
        for value in passed:
            _add(found, answer, float(value))
    return found


def pairs_with_first(found: ByQuestion, variant: int) -> list[tuple[float, float]]:
    """The first variant's mean and this one's, for every question that has both."""
    return [(fmean(by[0]), fmean(by[variant])) for by in found.values() if {0, variant} <= by.keys()]


def _add(found: ByQuestion, answer: StoredAnswer, value: float) -> None:
    found.setdefault(answer.position, {}).setdefault(answer.variant, []).append(value)


def _failed(answer: StoredAnswer) -> bool:
    result = answer.result
    return any(v.passed is False for v in result.verdicts) or any(not c.passed for c in result.checks)


def _variant(
    answers: Sequence[StoredAnswer],
    index: int,
    metrics: Sequence[MetricName],
    criteria: Sequence[int | None],
    checks: Sequence[int],
) -> VariantSummary:
    mine = [a for a in answers if a.variant == index]
    done = [a.result for a in mine if a.status is AnswerStatus.DONE]
    return VariantSummary(
        means=tuple(_mean(metric, _values(scores(mine, metric), index)) for metric in metrics),
        verdicts=tuple(_count(key, _values(passes(mine, Compared.CRITERION, key), index)) for key in criteria),
        checks=tuple(_count(key, _values(passes(mine, Compared.CHECK, key), index)) for key in checks),
        answered=len(done),
        failed=sum(a.status is AnswerStatus.FAILED for a in mine),
        input_tokens=sum(a.result.input_tokens for a in mine),
        output_tokens=sum(a.result.output_tokens for a in mine),
        mean_latency_ms=sum(r.latency_ms for r in done) // len(done) if done else None,
    )


def _values(found: ByQuestion, variant: int) -> list[list[float]]:
    return [by[variant] for by in found.values()]


def _mean(metric: MetricName, questions: Sequence[Sequence[float]]) -> MetricMean:
    repeated = [stdev(values) for values in questions if len(values) > 1]
    return MetricMean(
        metric,
        mean=fmean(fmean(values) for values in questions) if questions else None,
        scored=sum(map(len, questions)),
        spread=fmean(repeated) if repeated else None,
    )


def _count(key: int | None, questions: Sequence[Sequence[float]]) -> VerdictCount:
    repeated = [values for values in questions if len(values) > 1]
    return VerdictCount(
        key,
        passed=int(sum(map(sum, questions))),
        judged=sum(map(len, questions)),
        steady=sum(len(set(values)) == 1 for values in repeated) / len(repeated) if repeated else None,
    )


def _compare(
    answers: Sequence[StoredAnswer], metric: MetricName, other: int, certainty: Certainty | None
) -> MetricComparison:
    differences = [this - first for first, this in pairs_with_first(scores(answers, metric), other)]
    better = sum(d >= SAME_WITHIN for d in differences)
    worse = sum(d <= -SAME_WITHIN for d in differences)
    return MetricComparison(
        variant=other,
        metric=metric,
        compared=len(differences),
        difference=fmean(differences) if differences else None,
        better=better,
        worse=worse,
        same=len(differences) - better - worse,
        certainty=certainty,
    )


def _compare_passes(
    answers: Sequence[StoredAnswer], of: Compared, key: int | None, other: int, certainty: Certainty | None
) -> VerdictComparison:
    pairs = pairs_with_first(passes(answers, of, key), other)
    return VerdictComparison(
        variant=other,
        criterion=key,
        compared=len(pairs),
        better=sum(this > first for first, this in pairs),
        worse=sum(this < first for first, this in pairs),
        same=sum(this == first for first, this in pairs),
        certainty=certainty,
    )
