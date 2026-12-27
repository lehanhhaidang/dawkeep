"""What an evaluation found: the mean of each metric, how many answers met each criterion, and how each variant did
against the first one, the baseline."""

from collections.abc import Sequence
from dataclasses import dataclass

from enums.evaluation import AnswerStatus, MetricName
from services.evaluation.run_contracts import StoredAnswer

SAME_WITHIN = 0.01
"""Scores closer than this count as the same."""


@dataclass(frozen=True, slots=True)
class MetricMean:
    metric: MetricName
    mean: float | None
    """None when no answer has this score."""
    scored: int


@dataclass(frozen=True, slots=True)
class VerdictCount:
    criterion: int | None
    """Index into the shared criteria; None sums the criteria of single questions."""
    passed: int
    judged: int


@dataclass(frozen=True, slots=True)
class VariantSummary:
    means: tuple[MetricMean, ...]
    verdicts: tuple[VerdictCount, ...]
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


@dataclass(frozen=True, slots=True)
class VerdictComparison:
    """A variant against the first, only over questions judged for both."""

    variant: int
    criterion: int | None
    compared: int
    better: int
    """Only this variant passed."""
    worse: int
    """Only the first passed."""
    same: int


@dataclass(frozen=True, slots=True)
class EvaluationSummary:
    variants: tuple[VariantSummary, ...]
    comparison: tuple[MetricComparison, ...]
    """Every metric of the second variant, then of the third, and so on. Empty for a single variant."""
    criteria_comparison: tuple[VerdictComparison, ...]
    """In the same order. Empty for a single variant."""
    failed_criteria: int
    """Questions where an answer failed a criterion."""


def summarize(
    answers: Sequence[StoredAnswer], metrics: Sequence[MetricName], criteria: int, variants: int
) -> EvaluationSummary:
    """`criteria` is the number of shared ones."""
    keys: list[int | None] = [*range(criteria)]
    if any(a.criterion for a in answers):
        keys.append(None)
    others = range(1, variants)
    return EvaluationSummary(
        variants=tuple(
            _variant([a for a in answers if a.variant == index], metrics, keys) for index in range(variants)
        ),
        comparison=tuple(_compare(answers, metric, other) for other in others for metric in metrics),
        criteria_comparison=tuple(_compare_verdicts(answers, key, other) for other in others for key in keys),
        failed_criteria=len({a.position for a in answers if any(v.passed is False for v in a.result.verdicts)}),
    )


def _variant(
    answers: Sequence[StoredAnswer], metrics: Sequence[MetricName], criteria: Sequence[int | None]
) -> VariantSummary:
    done = [a.result for a in answers if a.status is AnswerStatus.DONE]
    verdicts = [v for r in done for v in r.verdicts if v.passed is not None]
    means = []
    for metric in metrics:
        values = [r.scores[metric] for r in done if r.scores and metric in r.scores]
        means.append(MetricMean(metric, sum(values) / len(values) if values else None, len(values)))
    return VariantSummary(
        means=tuple(means),
        verdicts=tuple(
            VerdictCount(
                key,
                passed=sum(v.criterion == key and v.passed is True for v in verdicts),
                judged=sum(v.criterion == key for v in verdicts),
            )
            for key in criteria
        ),
        answered=len(done),
        failed=sum(a.status is AnswerStatus.FAILED for a in answers),
        input_tokens=sum(a.result.input_tokens for a in answers),
        output_tokens=sum(a.result.output_tokens for a in answers),
        mean_latency_ms=sum(r.latency_ms for r in done) // len(done) if done else None,
    )


def _compare(answers: Sequence[StoredAnswer], metric: MetricName, other: int) -> MetricComparison:
    scores: dict[int, dict[int, float]] = {}
    for answer in answers:
        if answer.result.scores and metric in answer.result.scores:
            scores.setdefault(answer.position, {})[answer.variant] = answer.result.scores[metric]
    differences = [found[other] - found[0] for found in scores.values() if {0, other} <= found.keys()]
    better = sum(d >= SAME_WITHIN for d in differences)
    worse = sum(d <= -SAME_WITHIN for d in differences)
    return MetricComparison(
        variant=other,
        metric=metric,
        compared=len(differences),
        difference=sum(differences) / len(differences) if differences else None,
        better=better,
        worse=worse,
        same=len(differences) - better - worse,
    )


def _compare_verdicts(answers: Sequence[StoredAnswer], criterion: int | None, other: int) -> VerdictComparison:
    judged: dict[int, dict[int, bool]] = {}
    for answer in answers:
        for verdict in answer.result.verdicts:
            if verdict.criterion == criterion and verdict.passed is not None:
                judged.setdefault(answer.position, {})[answer.variant] = verdict.passed
    pairs = [(found[0], found[other]) for found in judged.values() if {0, other} <= found.keys()]
    return VerdictComparison(
        variant=other,
        criterion=criterion,
        compared=len(pairs),
        better=sum(this and not first for first, this in pairs),
        worse=sum(first and not this for first, this in pairs),
        same=sum(first == this for first, this in pairs),
    )
