"""Work through an evaluation, a few answers at a time (spec P7-02, item 4).

Invariants:
- One worker at a time holds an evaluation, so no answer is asked for twice at once.
- No worker waits for a workflow: its run needs a worker too, and with all of them waiting nothing would move. The
  answer stays `asked`, and a later task looks whether the run ended (spec EV-01, 4.4).
- A stopped or deleted evaluation gets no new answers; the ones being made are finished.
- A model that is not usable any more ends the evaluation before another answer is paid for.
"""

import logging
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from enums.evaluation import ACTIVE_EVALUATIONS, EvaluationStatus
from libs.caller import WorkspaceId
from libs.clock import utcnow
from services.chat.contracts import Owner
from services.evaluation.agent_answers import AgentAnswers
from services.evaluation.contracts import EvaluationRow, InvalidEvaluationRequestError, JudgeUsage, ScoringRequest
from services.evaluation.run_contracts import (
    AgentVariant,
    AnswerId,
    AnswerNotStartedError,
    AnswerResult,
    AnswerRunMissingError,
    ClaimedAnswer,
    Evaluation,
    EvaluationAgentNotFoundError,
    EvaluationId,
    EvaluationLock,
    EvaluationNotFoundError,
    EvaluationQueue,
    EvaluationStore,
    WorkflowAnswers,
    WorkflowVariant,
    conversation_scope,
)
from services.evaluation.service import EvaluationService

logger = logging.getLogger(__name__)

AGENT_DELETED = "agent_deleted"
TIMED_OUT = "answer_timed_out"
SCORING_FAILED = "scoring_failed"
UNEXPECTED = "internal_error"


class Progress(StrEnum):
    MORE = "more"
    DONE = "done"
    WAITING = "waiting"
    """Only workflow runs are left to wait for; look again later."""
    BUSY = "busy"
    """Another worker holds the evaluation; it may have died."""


@dataclass(frozen=True, slots=True)
class EvaluationWorker:
    store: EvaluationStore
    agents: AgentAnswers
    scoring: EvaluationService
    lock: EvaluationLock
    queue: EvaluationQueue
    parallel: int
    """Answers in the making at once, those of workflow runs included."""
    workflows: WorkflowAnswers
    workflow_timeout: timedelta
    clock: Callable[[], datetime] = utcnow

    def advance(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> Progress:
        with self.lock.hold(evaluation_id) as held:
            return self._advance(workspace_id, evaluation_id) if held else Progress.BUSY

    def fail_unexpectedly(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> None:
        self.store.finish(workspace_id, evaluation_id, EvaluationStatus.FAILED, UNEXPECTED)

    def _advance(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> Progress:
        try:
            evaluation = self.store.get(workspace_id, evaluation_id)
        except EvaluationNotFoundError:
            return Progress.DONE
        if evaluation.status not in ACTIVE_EVALUATIONS or not self._scorable(workspace_id, evaluation):
            return Progress.DONE
        answered: dict[ClaimedAnswer, AnswerResult] = {}
        waiting = 0
        for item in self.store.asked(workspace_id, evaluation_id):
            result = self._collect(workspace_id, evaluation, item)
            if result is None:
                waiting += 1
            else:
                answered[item] = result
        room = self.parallel - waiting
        claimed = self.store.claim(workspace_id, evaluation_id, room) if room > 0 else []
        begun = [item for item in claimed if item.workflow_run_id is not None]
        for item in begun:
            if refused := self._begin(workspace_id, evaluation, item):
                answered[item] = refused
        self._stop_when_over(workspace_id, evaluation_id, begun)
        answered |= self._ask_agents(workspace_id, evaluation, [i for i in claimed if i.workflow_run_id is None])
        if answered:
            return self._keep(workspace_id, evaluation, answered)
        if waiting or begun:
            return Progress.WAITING
        self.store.finish(workspace_id, evaluation_id, EvaluationStatus.COMPLETED)
        return Progress.DONE

    def _scorable(self, workspace_id: WorkspaceId, evaluation: Evaluation) -> bool:
        """False, with the evaluation failed, when a scoring model is gone."""
        try:
            self.scoring.check(workspace_id, _scoring(evaluation))
        except InvalidEvaluationRequestError as error:
            self.store.finish(workspace_id, evaluation.id, EvaluationStatus.FAILED, error.code)
            return False
        return True

    # ---------- workflows ----------

    def _begin(self, workspace_id: WorkspaceId, evaluation: Evaluation, item: ClaimedAnswer) -> AnswerResult | None:
        """Start the run of an answer. A result only when it cannot be asked; with a full queue it waits again."""
        variant = evaluation.variants[item.variant]
        assert isinstance(variant, WorkflowVariant)
        graph = self.store.snapshot(workspace_id, evaluation.id, item.variant)["graph"]
        try:
            if not self.workflows.begin(workspace_id, variant, graph, item):
                self.store.release(workspace_id, evaluation.id, [item.id])
        except AnswerNotStartedError as error:
            return AnswerResult(error_code=error.code)
        return None

    def _collect(self, workspace_id: WorkspaceId, evaluation: Evaluation, item: ClaimedAnswer) -> AnswerResult | None:
        """What the run of an `asked` answer gave; None while it runs."""
        assert item.workflow_run_id is not None
        try:
            result = self.workflows.result(workspace_id, item.workflow_run_id)
        except AnswerRunMissingError:
            # The worker that chose the id died before it started the run, or the run went with its workflow.
            result = self._begin(workspace_id, evaluation, item)
        if result is None and item.asked_at is not None and self.clock() - item.asked_at > self.workflow_timeout:
            self.workflows.stop(workspace_id, item.workflow_run_id)
            return AnswerResult(error_code=TIMED_OUT)
        return result

    def _stop_when_over(
        self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, begun: Sequence[ClaimedAnswer]
    ) -> None:
        """An evaluation cancelled between choosing its answers and starting their runs could not stop them."""
        if not begun:
            return
        try:
            over = self.store.get(workspace_id, evaluation_id).status not in ACTIVE_EVALUATIONS
        except EvaluationNotFoundError:
            over = True
        for item in begun if over else ():
            if item.workflow_run_id is not None:
                self.workflows.stop(workspace_id, item.workflow_run_id)

    # ---------- agents ----------

    def _ask_agents(
        self, workspace_id: WorkspaceId, evaluation: Evaluation, claimed: Sequence[ClaimedAnswer]
    ) -> dict[ClaimedAnswer, AnswerResult]:
        if not claimed:
            return {}
        owners = {index: self._owner(workspace_id, evaluation, index) for index in {item.variant for item in claimed}}

        def ask(item: ClaimedAnswer) -> AnswerResult:
            variant, owner = evaluation.variants[item.variant], owners[item.variant]
            if owner is None or not isinstance(variant, AgentVariant):
                return AnswerResult(error_code=AGENT_DELETED)
            scope = conversation_scope(evaluation.id)
            return self.agents.ask(owner, scope, variant, item.question, use_tools=evaluation.use_tools)

        with ThreadPoolExecutor(max_workers=len(claimed), thread_name_prefix="evaluation") as pool:
            asked = [pool.submit(copy_context().run, ask, item) for item in claimed]
            return {item: future.result() for item, future in zip(claimed, asked, strict=True)}

    def _owner(self, workspace_id: WorkspaceId, evaluation: Evaluation, index: int) -> Owner | None:
        """The channel to ask an agent on; None when the agent is gone."""
        variant = evaluation.variants[index]
        if not isinstance(variant, AgentVariant):
            return None
        try:
            return self.store.channel(workspace_id, variant.app_id)[0]
        except EvaluationAgentNotFoundError:
            return None

    # ---------- scores ----------

    def _keep(
        self, workspace_id: WorkspaceId, evaluation: Evaluation, answered: dict[ClaimedAnswer, AnswerResult]
    ) -> Progress:
        by_id = {item.id: result for item, result in answered.items()}
        results, usage = self._score(workspace_id, evaluation, list(answered), by_id)
        if self.store.save(workspace_id, evaluation.id, results, usage):
            return Progress.MORE
        self.store.forget_conversations(workspace_id, evaluation.id)
        return Progress.DONE

    def _score(
        self,
        workspace_id: WorkspaceId,
        evaluation: Evaluation,
        claimed: Sequence[ClaimedAnswer],
        answered: dict[AnswerId, AnswerResult],
    ) -> tuple[dict[AnswerId, AnswerResult], JudgeUsage]:
        """The results with their scores. Failed answers are kept as they are and cost no judge call."""
        good = [item for item in claimed if answered[item.id].error_code is None]
        rows = [
            EvaluationRow(
                question=item.question,
                answer=answered[item.id].answer,
                contexts=answered[item.id].contexts,
                expected_answer=item.expected_answer,
                tools=answered[item.id].tools,
                criterion=item.criterion,
            )
            for item in good
        ]
        try:
            scored = self.scoring.score(workspace_id, rows, _scoring(evaluation))
        except Exception:
            logger.exception("scoring answers of evaluation %s failed", evaluation.id)
            failed = {item.id: replace(answered[item.id], error_code=SCORING_FAILED) for item in good}
            return {**answered, **failed}, JudgeUsage()
        with_scores = {
            item.id: replace(answered[item.id], scores=row.scores, problems=row.problems, verdicts=row.verdicts)
            for item, row in zip(good, scored.rows, strict=True)
        }
        return {**answered, **with_scores}, scored.judge_usage


def _scoring(evaluation: Evaluation) -> ScoringRequest:
    # A judge was only kept when a metric or a criterion needs it, maybe that of a question scored another time.
    return ScoringRequest(
        evaluation.metrics,
        evaluation.judge,
        evaluation.embedding,
        evaluation.criteria,
        own_criteria=evaluation.judge is not None,
    )
