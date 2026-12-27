"""Marking answers once, and the board that says where an approach goes wrong (spec EV-06, 3.3 and 3.5)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from libs.caller import AdminCaller, WorkspaceId
from services.evaluation.board import VariantBoard, variant_board
from services.evaluation.outcomes import Mark, decide, learned, marked, with_known
from services.evaluation.run_contracts import (
    AnswerId,
    AnswerNotReadyError,
    AnswerResult,
    Evaluation,
    EvaluationId,
    EvaluationStore,
    KnownResults,
    StepNotInAnswerError,
    StoredAnswer,
    approach_id,
)


@dataclass(frozen=True, slots=True)
class Board:
    evaluation: Evaluation
    variants: tuple[VariantBoard, ...]
    answers: tuple[StoredAnswer, ...]
    """Without their long texts."""


@dataclass(frozen=True, slots=True)
class Looked:
    """One answer to look at."""

    answer: StoredAnswer
    good_before: Mapping[str, str]
    """What was marked good last for the same case, by step."""


@dataclass(frozen=True, slots=True)
class ReviewService:
    store: EvaluationStore
    known: KnownResults

    def board(self, caller: AdminCaller, evaluation_id: EvaluationId) -> Board:
        """Raises `EvaluationNotFoundError`."""
        workspace_id = caller.workspace_id
        evaluation = self.store.get(workspace_id, evaluation_id)
        answers = sorted(
            self.store.scores(workspace_id, evaluation_id), key=lambda a: (a.position, a.variant, a.repeat)
        )
        earlier = self.store.earlier(workspace_id, evaluation)
        loaded: dict[EvaluationId, list[StoredAnswer]] = {}
        boards = []
        for index in range(len(evaluation.variants)):
            last = None
            if found := _last_of(earlier, approach_id(evaluation.variants[index])):
                run, variant = found
                if run.id not in loaded:
                    loaded[run.id] = self.store.scores(workspace_id, run.id)
                last = run.id, run.created_at, [a for a in loaded[run.id] if a.variant == variant]
            boards.append(variant_board([a for a in answers if a.variant == index], last))
        return Board(evaluation, tuple(boards), tuple(answers))

    def look(self, caller: AdminCaller, evaluation_id: EvaluationId, answer_id: AnswerId) -> Looked:
        """Raises `EvaluationNotFoundError` or `AnswerNotFoundError`."""
        workspace_id = caller.workspace_id
        evaluation = self.store.get(workspace_id, evaluation_id)
        answer = self.store.answer(workspace_id, evaluation_id, answer_id)
        approach = approach_id(evaluation.variants[answer.variant])
        before = self.known.good_values(workspace_id, approach, answer.question_id) if answer.question_id else {}
        return Looked(answer, before)

    def mark(self, caller: AdminCaller, evaluation_id: EvaluationId, answer_id: AnswerId, mark: Mark) -> Looked:
        """Remember it, and decide again about the other answers to the same case that no person marked.

        Raises `EvaluationNotFoundError`, `AnswerNotFoundError`, `AnswerNotReadyError`, or `StepNotInAnswerError`."""
        workspace_id = caller.workspace_id
        evaluation = self.store.get(workspace_id, evaluation_id)
        answer = self.store.answer(workspace_id, evaluation_id, answer_id)
        parts = answer.result.parts
        if answer.result.outcome is None or not parts:
            raise AnswerNotReadyError
        if mark.step is not None and mark.step not in {item.key for item in parts}:
            raise StepNotInAnswerError
        found, question_id = learned(parts, mark), answer.question_id
        approach = approach_id(evaluation.variants[answer.variant])
        if question_id is not None:
            values = {(item.key, item.digest): item.value for item in parts}
            self.known.remember(workspace_id, approach, question_id, found, values)
        settled = {answer.id: replace(answer.result, parts=with_known(parts, found), outcome=marked(mark))}
        if question_id is not None:
            settled |= self._again(workspace_id, evaluation, answer, approach)
        self.store.settle(workspace_id, evaluation_id, settled)
        return self.look(caller, evaluation_id, answer_id)

    def _again(
        self, workspace_id: WorkspaceId, evaluation: Evaluation, answer: StoredAnswer, approach: UUID
    ) -> dict[AnswerId, AnswerResult]:
        assert answer.question_id is not None
        known = self.known.of(workspace_id, approach, [answer.question_id]).get(answer.question_id, {})
        others = [
            other
            for other in self.store.scores(workspace_id, evaluation.id)
            if other.id != answer.id
            and other.question_id == answer.question_id
            and approach_id(evaluation.variants[other.variant]) == approach
            and other.result.outcome is not None
            and other.result.outcome.by != "person"
        ]
        found = {}
        for other in others:
            result = replace(other.result, parts=with_known(other.result.parts, known))
            decided = decide(result, evaluation.checks)
            # A judge that found the same meaning is not asked again, and nothing new speaks against it.
            keeps = (
                decided.state == "review" and other.result.outcome is not None and other.result.outcome.by == "meaning"
            )
            found[other.id] = replace(result, outcome=other.result.outcome if keeps else decided)
        return found


def _last_of(earlier: Sequence[Evaluation], approach: UUID) -> tuple[Evaluation, int] | None:
    """The newest run that asked it, and as which variant."""
    for run in earlier:
        for index, variant in enumerate(run.variants):
            counts = run.outcomes[index]
            if approach_id(variant) == approach and counts.good + counts.wrong + counts.review:
                return run, index
    return None
