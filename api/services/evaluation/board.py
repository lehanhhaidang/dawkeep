"""Where an approach goes wrong, what looks strange, and what changed since its last run (spec EV-06, 3.5 and 3.6).

Pure: everything is counted from the facts of the answers, without their long texts.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from enums.evaluation import OutcomeState, PartProblem, PartState, SignalCode
from enums.workflows import NodeType
from services.evaluation.parts import ANSWER, Part
from services.evaluation.run_contracts import EvaluationId, StoredAnswer

FEWEST_THE_SAME = 3
"""Different cases before the same result for all of them is strange."""
DECIDING = frozenset(
    {NodeType.LLM, NodeType.AGENT, NodeType.KNOWLEDGE, NodeType.TOOL, NodeType.HTTP_REQUEST, NodeType.CODE, "answer"}
)
"""Steps whose result should depend on the case; a template or a filter may well give the same."""
PROBLEMS = {
    PartProblem.FAILED: SignalCode.FAILED,
    PartProblem.EMPTY: SignalCode.EMPTY,
    PartProblem.NOTHING_FOUND: SignalCode.NOTHING_FOUND,
    PartProblem.TOOLS_LEFT_OUT: SignalCode.TOOLS_LEFT_OUT,
    PartProblem.TOOL_REFUSED: SignalCode.TOOL_REFUSED,
}


@dataclass(frozen=True, slots=True)
class StepCount:
    key: str
    name: str
    kind: str
    reached: int
    """Answers in which it ran."""
    good: int
    broken: int
    """Answers that began to go wrong here."""


@dataclass(frozen=True, slots=True)
class Signal:
    code: SignalCode
    step: str
    name: str
    positions: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class SinceLast:
    evaluation_id: EvaluationId
    created_at: datetime
    better: tuple[int, ...]
    """Positions of the cases in the newer run."""
    broke: tuple[int, ...]
    still_wrong: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class VariantBoard:
    good: int
    wrong: int
    review: int
    """Cases, not answers: with repeats, one wrong answer makes the case wrong."""
    steps: tuple[StepCount, ...]
    signals: tuple[Signal, ...]
    since_last: SinceLast | None


def variant_board(
    answers: Sequence[StoredAnswer], last: tuple[EvaluationId, datetime, Sequence[StoredAnswer]] | None
) -> VariantBoard:
    """`answers` and `last` are of one approach."""
    states = _case_states(answers)
    of = list(states.values())
    return VariantBoard(
        good=of.count(OutcomeState.GOOD),
        wrong=of.count(OutcomeState.WRONG),
        review=of.count(OutcomeState.REVIEW),
        steps=_steps(answers),
        signals=tuple(_signals(answers)),
        since_last=None if last is None else _since(answers, states, *last),
    )


def part_states(answer: StoredAnswer) -> list[PartState]:
    """One per part: everything before the step that broke is fine, everything after it only followed."""
    outcome, parts = answer.result.outcome, answer.result.parts
    if outcome is None or outcome.state is OutcomeState.REVIEW:
        return [_known(item) for item in parts]
    if outcome.state is OutcomeState.GOOD:
        return [PartState.GOOD] * len(parts)
    keys = [item.key for item in parts]
    if outcome.step not in keys:
        return [PartState.WRONG if item.key == ANSWER else _known(item) for item in parts]
    broken = keys.index(outcome.step)
    return [
        PartState.GOOD if index < broken else PartState.WRONG if index == broken else PartState.AFTER
        for index in range(len(parts))
    ]


def _known(item: Part) -> PartState:
    return {True: PartState.GOOD, False: PartState.WRONG, None: PartState.UNSURE}[item.known]


def _case_states(answers: Iterable[StoredAnswer]) -> dict[int, OutcomeState]:
    """By position, for cases whose answers all have an outcome."""
    found: dict[int, list[OutcomeState | None]] = {}
    for answer in answers:
        outcome = answer.result.outcome
        found.setdefault(answer.position, []).append(outcome.state if outcome else None)
    return {position: _worst(states) for position, states in found.items() if None not in states}


def _worst(states: Sequence[OutcomeState | None]) -> OutcomeState:
    for state in (OutcomeState.WRONG, OutcomeState.REVIEW):
        if state in states:
            return state
    return OutcomeState.GOOD


def _steps(answers: Sequence[StoredAnswer]) -> tuple[StepCount, ...]:
    """In the order of the answer that went through most of them."""
    longest = max((a.result.parts for a in answers), key=len, default=())
    seen = {item.key: item for item in longest}
    for answer in answers:
        for item in answer.result.parts:
            seen.setdefault(item.key, item)
    order = [key for key in seen if key != ANSWER] + ([ANSWER] if ANSWER in seen else [])
    states = [
        (item.key, state)
        for answer in answers
        for item, state in zip(answer.result.parts, part_states(answer), strict=True)
    ]
    return tuple(
        StepCount(
            key,
            seen[key].name,
            seen[key].kind,
            reached=sum(k == key for k, _ in states),
            good=states.count((key, PartState.GOOD)),
            broken=states.count((key, PartState.WRONG)),
        )
        for key in order
    )


def _signals(answers: Sequence[StoredAnswer]) -> Iterable[Signal]:
    by_step: dict[str, list[tuple[StoredAnswer, Part]]] = {}
    for answer in answers:
        for item in answer.result.parts:
            by_step.setdefault(item.key, []).append((answer, item))
    for key, given in by_step.items():
        name = given[0][1].name
        for problem, code in PROBLEMS.items():
            if found := _positions(a for a, item in given if item.problem is problem):
                yield Signal(code, key, name, found)
        if same := _always_the_same(given):
            yield Signal(SignalCode.ALWAYS_THE_SAME, key, name, same)
        if unsteady := _unsteady(given):
            yield Signal(SignalCode.CHANGES_EACH_TIME, key, name, unsteady)


def _always_the_same(given: Sequence[tuple[StoredAnswer, Part]]) -> tuple[int, ...]:
    if given[0][1].kind not in DECIDING or any(item.problem for _, item in given):
        return ()
    if len({a.position for a, _ in given}) < FEWEST_THE_SAME or len({item.digest for _, item in given}) > 1:
        return ()
    return _positions(a for a, _ in given)


def _unsteady(given: Sequence[tuple[StoredAnswer, Part]]) -> tuple[int, ...]:
    results: dict[int, set[str]] = {}
    for answer, item in given:
        if not item.free:
            results.setdefault(answer.position, set()).add(item.digest)
    return tuple(sorted(position for position, digests in results.items() if len(digests) > 1))


def _positions(answers: Iterable[StoredAnswer]) -> tuple[int, ...]:
    return tuple(sorted({answer.position for answer in answers}))


def _since(
    answers: Sequence[StoredAnswer],
    states: Mapping[int, OutcomeState],
    evaluation_id: EvaluationId,
    created_at: datetime,
    before: Sequence[StoredAnswer],
) -> SinceLast:
    cases: dict[int, UUID | None] = {a.position: a.question_id for a in answers}
    earlier_positions = {a.question_id: a.position for a in before if a.question_id}
    earlier_states = _case_states(before)
    changes: dict[tuple[OutcomeState | None, OutcomeState], list[int]] = {}
    for position, state in sorted(states.items()):
        question = cases[position]
        was = earlier_states.get(earlier_positions[question]) if question in earlier_positions else None
        changes.setdefault((was, state), []).append(position)
    good, wrong = OutcomeState.GOOD, OutcomeState.WRONG
    return SinceLast(
        evaluation_id,
        created_at,
        better=tuple(changes.get((wrong, good), ())),
        broke=tuple(changes.get((good, wrong), ())),
        still_wrong=tuple(changes.get((wrong, wrong), ())),
    )
