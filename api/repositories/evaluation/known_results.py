"""SQL implementation of `KnownResults`. Every statement filters by `workspace_id`."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql import ColumnElement

from libs.caller import WorkspaceId
from libs.clock import utcnow
from models import EvaluationDatasetRow, EvaluationKnownResult
from services.evaluation.parts import ANSWER


class SqlKnownResults:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def of(
        self, workspace_id: WorkspaceId, approach_id: UUID, questions: Sequence[UUID]
    ) -> Mapping[UUID, Mapping[tuple[str, str], bool]]:
        statement = select(
            EvaluationKnownResult.question_id,
            EvaluationKnownResult.step,
            EvaluationKnownResult.digest,
            EvaluationKnownResult.good,
        ).where(*_mine(workspace_id, approach_id), EvaluationKnownResult.question_id.in_(questions))
        found: dict[UUID, dict[tuple[str, str], bool]] = {}
        with self._sessions() as session:
            for question_id, step, digest, good in session.execute(statement):
                found.setdefault(question_id, {})[step, digest] = good
        return found

    def good_answers(
        self, workspace_id: WorkspaceId, approach_id: UUID, questions: Sequence[UUID]
    ) -> Mapping[UUID, str]:
        statement = _good(workspace_id, approach_id).where(
            EvaluationKnownResult.question_id.in_(questions), EvaluationKnownResult.step == ANSWER
        )
        with self._sessions() as session:
            # The newest comes last and stays.
            return {row.question_id: row.value for row in session.scalars(statement)}

    def good_values(self, workspace_id: WorkspaceId, approach_id: UUID, question_id: UUID) -> Mapping[str, str]:
        statement = _good(workspace_id, approach_id).where(EvaluationKnownResult.question_id == question_id)
        with self._sessions() as session:
            return {row.step: row.value for row in session.scalars(statement)}

    def remember(
        self,
        workspace_id: WorkspaceId,
        approach_id: UUID,
        question_id: UUID,
        found: Mapping[tuple[str, str], bool],
        values: Mapping[tuple[str, str], str],
    ) -> None:
        now = utcnow()
        with self._sessions.begin() as session:
            # Locked, so two marks on one case at once cannot both add the same row.
            case = session.scalar(
                select(EvaluationDatasetRow.id)
                .where(EvaluationDatasetRow.workspace_id == workspace_id, EvaluationDatasetRow.id == question_id)
                .with_for_update()
            )
            if case is None:
                return
            rows = session.scalars(
                select(EvaluationKnownResult).where(
                    *_mine(workspace_id, approach_id), EvaluationKnownResult.question_id == question_id
                )
            )
            stored = {(row.step, row.digest): row for row in rows}
            for key, good in found.items():
                if (row := stored.get(key)) is not None:
                    row.good, row.updated_at = good, now
                    continue
                step, digest = key
                session.add(
                    EvaluationKnownResult(
                        workspace_id=workspace_id,
                        approach_id=approach_id,
                        question_id=question_id,
                        step=step,
                        digest=digest,
                        value=values.get(key, ""),
                        good=good,
                    )
                )


def _mine(workspace_id: WorkspaceId, approach_id: UUID) -> tuple[ColumnElement[bool], ...]:
    return (EvaluationKnownResult.workspace_id == workspace_id, EvaluationKnownResult.approach_id == approach_id)


def _good(workspace_id: WorkspaceId, approach_id: UUID):
    return (
        select(EvaluationKnownResult)
        .where(*_mine(workspace_id, approach_id), EvaluationKnownResult.good.is_(True))
        .order_by(EvaluationKnownResult.updated_at)
    )
