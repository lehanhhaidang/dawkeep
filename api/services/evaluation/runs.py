"""Question sets and evaluations as admins use them (spec P7-02)."""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from enums.evaluation import ACTIVE_EVALUATIONS, CheckKind, EvaluationStatus, QuestionSetStatus
from libs.caller import AdminCaller, WorkspaceId
from services.chat.contracts import ChatConfigSource, ChatNotConfiguredError, ModelCredentials
from services.evaluation.checks import checked_checks
from services.evaluation.contracts import METRICS, ModelChoice, ScoringRequest, Verdict
from services.evaluation.question_files import Workbooks, checked_question, read_questions, template, template_for
from services.evaluation.run_contracts import (
    MAX_CRITERIA,
    MAX_CRITERION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PROMPT_LENGTH,
    MAX_VARIANTS,
    REPEATS,
    ActionsNotConfirmedError,
    AgentInput,
    AgentVariant,
    AnswerResult,
    Check,
    CheckResult,
    Evaluation,
    EvaluationAgentNotReadyError,
    EvaluationId,
    EvaluationInput,
    EvaluationQueue,
    EvaluationStore,
    InvalidEvaluationError,
    KnowledgeInput,
    KnowledgeVariant,
    MissingExpectationsError,
    MissingExpectedAnswersError,
    NewEvaluation,
    Page,
    Question,
    QuestionFieldNeededError,
    QuestionId,
    QuestionSet,
    QuestionSetEmptyError,
    QuestionSetId,
    QuestionSetNotReadyError,
    QuestionSetStore,
    SetupGoneError,
    SnapshotSource,
    StoredAnswer,
    StoredQuestion,
    Variant,
    VariantInput,
    WorkflowAnswers,
    WorkflowCopy,
    WorkflowFacts,
    WorkflowInput,
    WorkflowNeedsOtherInputsError,
    WorkflowTakesNoQuestionError,
    WorkflowVariant,
    WorkflowWaitsForPersonError,
)
from services.evaluation.service import EvaluationService
from services.evaluation.summary import EvaluationSummary, summarize
from services.evaluation.warnings import SetupWarning, warnings
from services.workflows.contracts import WorkflowId

MAX_LISTED = 100
VARIANT_LETTERS = "ABCD"
EXPECTED_BY: Mapping[CheckKind, tuple[str, Callable[[StoredQuestion], object]]] = {
    CheckKind.MUST_CONTAIN: ("must_contain", lambda q: q.expectations.must_contain),
    CheckKind.FOUND_DOCUMENTS: ("expected_documents", lambda q: q.expectations.documents),
    CheckKind.STEP_GIVES: ("expected_label", lambda q: q.expectations.label),
    CheckKind.EQUALS_EXPECTED: ("expected_answer", lambda q: q.expected_answer),
}
"""The column of a question set each check reads."""
_UNWRITABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
"""Control characters a spreadsheet cannot hold."""
MAX_CELL_LENGTH = 32_767


@dataclass(frozen=True, slots=True)
class QuestionSetService:
    store: QuestionSetStore
    workbooks: Workbooks
    max_rows: Callable[[], int]

    def template(self) -> bytes:
        return template(self.workbooks)

    def all(self, caller: AdminCaller) -> list[QuestionSet]:
        return self.store.all(caller.workspace_id)

    def get(self, caller: AdminCaller, set_id: QuestionSetId) -> tuple[QuestionSet, list[StoredQuestion]]:
        found = self.store.get(caller.workspace_id, set_id)
        return found, self.store.questions(caller.workspace_id, set_id)

    def upload(self, caller: AdminCaller, name: str, filename: str, data: bytes) -> tuple[QuestionSet, tuple[str, ...]]:
        """The new set and the columns of the file that are inputs of a workflow.

        Raises `InvalidQuestionFileError`, `InvalidEvaluationError`, or `QuestionSetNameTakenError`.
        """
        clean = set_name(name)
        questions, inputs = read_questions(filename, data, self.workbooks, self.max_rows())
        return self.store.create(caller.workspace_id, clean, questions), inputs

    def create_empty(self, caller: AdminCaller, name: str) -> QuestionSet:
        """Raises `InvalidEvaluationError` or `QuestionSetNameTakenError`."""
        return self.store.create(caller.workspace_id, set_name(name), [])

    def rename(self, caller: AdminCaller, set_id: QuestionSetId, name: str) -> QuestionSet:
        """Evaluations that used it keep the old name."""
        return self.store.rename(caller.workspace_id, set_id, set_name(name))

    def delete(self, caller: AdminCaller, set_id: QuestionSetId) -> None:
        self.store.delete(caller.workspace_id, set_id)

    def add_question(self, caller: AdminCaller, set_id: QuestionSetId, question: Question) -> StoredQuestion:
        """Raises `InvalidEvaluationError`, `QuestionSetNotFoundError`, or `QuestionSetFullError`."""
        checked = checked_question(question)
        return self.store.add_question(caller.workspace_id, set_id, checked, max_questions=self.max_rows())

    def replace_question(
        self, caller: AdminCaller, set_id: QuestionSetId, question_id: QuestionId, question: Question
    ) -> StoredQuestion:
        """Raises `InvalidEvaluationError` or `QuestionNotFoundError`."""
        checked = checked_question(question)
        return self.store.replace_question(caller.workspace_id, set_id, question_id, checked)

    def remove_question(self, caller: AdminCaller, set_id: QuestionSetId, question_id: QuestionId) -> None:
        self.store.remove_question(caller.workspace_id, set_id, question_id)


@dataclass(frozen=True, slots=True)
class EvaluationRunService:
    store: EvaluationStore
    question_sets: QuestionSetStore
    scoring: EvaluationService
    agents: ChatConfigSource
    credentials: ModelCredentials
    queue: EvaluationQueue
    workbooks: Workbooks
    max_active: Callable[[], int]
    workflows: WorkflowAnswers
    snapshots: SnapshotSource

    def start(self, caller: AdminCaller, wanted: EvaluationInput) -> Evaluation:
        """Everything that can be wrong is checked first, so a refused evaluation costs nothing.

        Raises `EvaluationsError`, `InvalidEvaluationRequestError`, or a `WorkflowsError` about a chosen workflow.
        """
        workspace_id = caller.workspace_id
        new, _, _ = self._plan(workspace_id, wanted)
        evaluation_id = self.store.create(workspace_id, new, max_active=self.max_active())
        self.queue.enqueue(workspace_id, evaluation_id)
        return self.store.get(workspace_id, evaluation_id)

    def preview(self, caller: AdminCaller, wanted: EvaluationInput) -> list[SetupWarning]:
        """What is probably wrong with this setup. Starts nothing; raises what `start` would, except that nobody
        confirmed the writing steps yet."""
        return warnings(*self._plan(caller.workspace_id, replace(wanted, confirm_actions=True)))

    def again(
        self, caller: AdminCaller, evaluation_id: EvaluationId, *, confirm_actions: bool, first: int | None
    ) -> Evaluation:
        """The same setup, to see what a change did. A single approach runs as it is now: an agent with its published
        prompt and its model, a workflow in its newest version, or its draft when that was tested. Compared variants
        stay as they were, or two of one agent would become the same.

        Raises `SetupGoneError`, and what `start` raises."""
        before = self.store.get(caller.workspace_id, evaluation_id)
        if before.question_set_id is None:
            raise SetupGoneError
        single = len(before.variants) == 1
        wanted = EvaluationInput(
            question_set_id=before.question_set_id,
            variants=tuple(self._as_input(caller.workspace_id, v, now=single) for v in before.variants),
            metrics=before.metrics,
            judge=before.judge,
            embedding=before.embedding,
            use_tools=before.use_tools,
            criteria=before.criteria,
            checks=before.checks,
            repeats=before.repeats,
            confirm_actions=confirm_actions,
            same_meaning=before.same_meaning,
            first=first,
        )
        return self.start(caller, wanted)

    def _as_input(self, workspace_id: WorkspaceId, variant: Variant, *, now: bool) -> VariantInput:
        if isinstance(variant, AgentVariant):
            return AgentInput(variant.app_id) if now else AgentInput(variant.app_id, variant.prompt, variant.model)
        if isinstance(variant, WorkflowVariant):
            version = variant.version
            if now and version is not None:
                version = self.workflows.published(workspace_id, variant.workflow_id) or version
            return WorkflowInput(variant.workflow_id, version, variant.question_field)
        return KnowledgeInput(variant.knowledge_base_ids, variant.method, variant.top_k, variant.score_threshold)

    def _plan(
        self, workspace_id: WorkspaceId, wanted: EvaluationInput
    ) -> tuple[NewEvaluation, tuple[str, ...], dict[int, tuple[str, ...]]]:
        """What would start, the inputs its cases have, and the Start fields of each workflow."""
        if not 1 <= len(wanted.variants) <= MAX_VARIANTS:
            raise InvalidEvaluationError(f"Choose between 1 and {MAX_VARIANTS} variants.")
        if wanted.repeats not in REPEATS:
            raise InvalidEvaluationError(f"Ask each question {', '.join(map(str, REPEATS))} times.")
        criteria, checks = _criteria(wanted.criteria), checked_checks(wanted.checks)
        questions = self.question_sets.get(workspace_id, wanted.question_set_id)
        scoring = ScoringRequest(
            wanted.metrics, wanted.judge, wanted.embedding, criteria, own_criteria=questions.with_criterion > 0
        )
        # A person's marks need no model, so nothing else has to be chosen.
        judged = bool(wanted.metrics or criteria or questions.with_criterion)
        metrics, judge, _ = self.scoring.check(workspace_id, scoring) if judged else ([], None, None)
        if wanted.same_meaning and judge is None:
            judge = self.scoring.model(workspace_id, wanted.judge)
        if questions.status is not QuestionSetStatus.READY:
            raise QuestionSetNotReadyError
        if not questions.questions:
            raise QuestionSetEmptyError
        if any(METRICS[m].needs_expected_answer for m in metrics) and not questions.with_expected_answer:
            raise MissingExpectedAnswersError
        cases = self.question_sets.questions(workspace_id, questions.id)
        _require_expectations(cases, checks)
        columns = tuple(dict.fromkeys(name for case in cases for name in case.inputs))
        chosen = [self._variant(workspace_id, variant, columns) for variant in wanted.variants]
        variants = tuple(variant for variant, _ in chosen)
        if len(set(variants)) != len(variants):
            raise InvalidEvaluationError("Two variants are the same. Change one of them.")
        copies = [copy for _, copy in chosen if copy is not None]
        if waits := _steps([c.facts for c in copies], lambda facts: facts.waits):
            raise WorkflowWaitsForPersonError(waits)
        writes = _steps([c.facts for c in copies], lambda facts: facts.writes)
        if writes and not wanted.confirm_actions:
            raise ActionsNotConfirmedError(writes)
        _require_steps(checks, [c.facts for c in copies])
        new = NewEvaluation(
            question_set=questions,
            variants=variants,
            snapshots=tuple(self._snapshot(workspace_id, variant, copy) for variant, copy in chosen),
            metrics=tuple(metrics),
            judge=wanted.judge if judge else None,
            embedding=wanted.embedding if any(METRICS[m].needs_embedding for m in metrics) else None,
            use_tools=wanted.use_tools,
            criteria=criteria,
            checks=checks,
            repeats=wanted.repeats,
            same_meaning=wanted.same_meaning,
            first=wanted.first,
        )
        fields = {
            index: copy.facts.fields for index, (_, copy) in enumerate(chosen) if copy is not None and copy.facts.fields
        }
        return new, columns, fields

    def workflow(self, caller: AdminCaller, workflow_id: WorkflowId, version: int | None) -> WorkflowFacts:
        """What to know before a version, or the draft, is chosen. Raises a `WorkflowsError` when it is missing or
        could not be published."""
        return self.workflows.copy(caller.workspace_id, workflow_id, version).facts

    def _variant(
        self, workspace_id: WorkspaceId, wanted: VariantInput, columns: Sequence[str]
    ) -> tuple[Variant, WorkflowCopy | None]:
        if isinstance(wanted, WorkflowInput):
            copy = self.workflows.copy(workspace_id, wanted.workflow_id, wanted.version)
            question_field = _question_field(copy.facts, wanted.question_field, columns)
            return WorkflowVariant(wanted.workflow_id, copy.facts.name, wanted.version, question_field), copy
        if isinstance(wanted, KnowledgeInput):
            return self._search(workspace_id, wanted), None
        owner, name = self.store.channel(workspace_id, wanted.app_id)
        try:
            config = self.agents.resolve(owner)
        except ChatNotConfiguredError as error:
            raise EvaluationAgentNotReadyError from error
        prompt, model = _tried(wanted, config.prompt_template, ModelChoice(config.provider, config.model))
        try:
            self.credentials.get(workspace_id, model.provider)
        except ChatNotConfiguredError as error:
            raise InvalidEvaluationError(f"Configure the {model.provider} provider first.") from error
        return AgentVariant(wanted.app_id, name, prompt, model), None

    def _search(self, workspace_id: WorkspaceId, wanted: KnowledgeInput) -> KnowledgeVariant:
        ids = tuple(dict.fromkeys(wanted.knowledge_base_ids))
        found = {base["id"]: base["name"] for base in self.snapshots.knowledge_bases(workspace_id, ids)}
        if not ids or len(found) != len(ids):
            raise InvalidEvaluationError("Choose knowledge bases that exist.")
        name = ", ".join(found[str(key)] for key in ids)[:MAX_NAME_LENGTH]
        return KnowledgeVariant(ids, name, wanted.method, wanted.top_k, wanted.score_threshold)

    def _snapshot(self, workspace_id: WorkspaceId, variant: Variant, copy: WorkflowCopy | None) -> dict[str, Any]:
        """What the variant runs with and reads. The graph is what runs; the rest is only a record."""
        if isinstance(variant, AgentVariant):
            return {"agent": self.snapshots.agent(workspace_id, variant.app_id)}
        if isinstance(variant, KnowledgeVariant):
            return {"knowledge_bases": self.snapshots.knowledge_bases(workspace_id, variant.knowledge_base_ids)}
        assert copy is not None
        return {
            "graph": dict(copy.graph),
            "knowledge_bases": self.snapshots.knowledge_bases(workspace_id, copy.knowledge_base_ids),
            "agents": [self.snapshots.agent(workspace_id, app_id) for app_id in copy.agent_ids],
            "sub_workflows": [dict(called) for called in copy.sub_workflows],
        }

    def template(self, caller: AdminCaller, workflow_id: WorkflowId, version: int | None) -> bytes:
        """A file with a column for every Start field. Raises a `WorkflowsError`."""
        facts = self.workflow(caller, workflow_id, version)
        return template_for(self.workbooks, facts.fields, takes_chat=facts.takes_chat)

    def all(self, caller: AdminCaller) -> list[Evaluation]:
        """The newest ones."""
        return self.store.newest(caller.workspace_id, MAX_LISTED)

    def get(self, caller: AdminCaller, evaluation_id: EvaluationId) -> tuple[Evaluation, EvaluationSummary]:
        evaluation = self.store.get(caller.workspace_id, evaluation_id)
        answers = self.store.scores(caller.workspace_id, evaluation_id)
        return evaluation, summarize(evaluation, answers)

    def answers(self, caller: AdminCaller, evaluation_id: EvaluationId, page: Page) -> list[StoredAnswer]:
        self.store.get(caller.workspace_id, evaluation_id)
        return self.store.answers(caller.workspace_id, evaluation_id, page)

    def cancel(self, caller: AdminCaller, evaluation_id: EvaluationId) -> Evaluation:
        """Agents finish the answers they are making; workflow runs stop, and their questions wait again. No new ones
        start. Does nothing once the evaluation ended."""
        evaluation = self.store.get(caller.workspace_id, evaluation_id)
        if evaluation.status in ACTIVE_EVALUATIONS:
            self.store.finish(caller.workspace_id, evaluation_id, EvaluationStatus.CANCELLED)
            for run_id in self.store.release(caller.workspace_id, evaluation_id):
                self.workflows.stop(caller.workspace_id, run_id)
        return self.store.get(caller.workspace_id, evaluation_id)

    def resume(self, caller: AdminCaller, evaluation_id: EvaluationId) -> Evaluation:
        """Answer what is missing or failed; finished answers are kept."""
        if self.store.resume(caller.workspace_id, evaluation_id, max_active=self.max_active()):
            self.queue.enqueue(caller.workspace_id, evaluation_id)
        return self.store.get(caller.workspace_id, evaluation_id)

    def delete(self, caller: AdminCaller, evaluation_id: EvaluationId) -> None:
        self.store.delete(caller.workspace_id, evaluation_id)

    def export(self, caller: AdminCaller, evaluation_id: EvaluationId) -> bytes:
        """A spreadsheet with one row per question and variant."""
        evaluation = self.store.get(caller.workspace_id, evaluation_id)
        metrics, shared = evaluation.metrics, range(len(evaluation.criteria))
        answers = self.store.answers(caller.workspace_id, evaluation_id)
        own = any(answer.criterion for answer in answers)
        rows: list[list[Any]] = [
            [
                *("row", "variant", "model", "question", "expected_answer", "answer"),
                *metrics,
                *(name for text in evaluation.criteria for name in (text, f"{text} (reason)")),
                *(("criterion", "criterion_result", "criterion_reason") if own else ()),
                *(name for title in map(_check_title, evaluation.checks) for name in (title, f"{title} (detail)")),
                *("repeat", "documents"),
                *("tools", "error", "approach", "kind", "version", "input_tokens", "output_tokens", "latency_ms"),
                *("outcome", "decided_by", "went_wrong_at", "outcome_reason"),
            ]
        ]
        for answer in answers:
            result, scores = answer.result, answer.result.scores or {}
            variant = evaluation.variants[answer.variant]
            rows.append(
                [
                    answer.position,
                    VARIANT_LETTERS[answer.variant],
                    variant.model.model if isinstance(variant, AgentVariant) else "",
                    answer.question,
                    answer.expected_answer or "",
                    result.answer,
                    *(scores.get(metric) for metric in metrics),
                    *(cell for index in shared for cell in _verdict_cells(result.verdicts, index)),
                    *((answer.criterion or "", *_verdict_cells(result.verdicts, None)) if own else ()),
                    *(cell for index in range(len(evaluation.checks)) for cell in _check_cells(result.checks, index)),
                    answer.repeat,
                    "; ".join(dict.fromkeys(result.documents)),
                    ", ".join(result.tools),
                    result.error_code or "",
                    variant.name,
                    variant.kind.value,
                    _version_text(variant),
                    result.input_tokens,
                    result.output_tokens,
                    result.latency_ms,
                    *_outcome_cells(result),
                ]
            )
        return self.workbooks.write([[_writable(cell) for cell in row] for row in rows])


def _require_expectations(cases: Sequence[StoredQuestion], checks: Sequence[Check]) -> None:
    """A check that no case can fail or pass would only look as if it had worked."""
    for column, has in [EXPECTED_BY[check.kind] for check in checks if check.kind in EXPECTED_BY]:
        if not any(has(case) for case in cases):
            raise MissingExpectationsError(column)


def set_name(name: str) -> str:
    clean = name.strip()
    if not clean or len(clean) > MAX_NAME_LENGTH:
        raise InvalidEvaluationError(f"Give the question set a name of at most {MAX_NAME_LENGTH} characters.")
    return clean


def _criteria(wanted: Sequence[str]) -> tuple[str, ...]:
    clean = tuple(" ".join(text.replace("\x00", "").split()) for text in wanted)
    if len(clean) > MAX_CRITERIA:
        raise InvalidEvaluationError(f"Write at most {MAX_CRITERIA} criteria.")
    if any(not 1 <= len(text) <= MAX_CRITERION_LENGTH for text in clean):
        raise InvalidEvaluationError(f"A criterion must have between 1 and {MAX_CRITERION_LENGTH} characters.")
    if len({text.casefold() for text in clean}) != len(clean):
        raise InvalidEvaluationError("The same criterion is written twice.")
    return clean


def _verdict_cells(verdicts: Sequence[Verdict], criterion: int | None) -> tuple[str, str]:
    """Pass or fail, empty when it was not judged, and the reason."""
    found = next((v for v in verdicts if v.criterion == criterion), None)
    if found is None or found.passed is None:
        return "", ""
    return "pass" if found.passed else "fail", found.reason


def _check_title(check: Check) -> str:
    settings = (check.text, check.number, check.step and f"{check.step}.{check.path}")
    return " ".join([check.kind.value, *(str(value) for value in settings if value is not None)])


def _check_cells(results: Sequence[CheckResult], check: int) -> tuple[str, str]:
    """Pass or fail, empty when it does not apply, and what was missing or found instead."""
    found = next((result for result in results if result.check == check), None)
    return ("", "") if found is None else ("pass" if found.passed else "fail", found.detail)


def _outcome_cells(result: AnswerResult) -> tuple[str, str, str, str]:
    found = result.outcome
    if found is None:
        return "", "", "", ""
    names = {item.key: item.name or item.kind for item in result.parts}
    return found.state, found.by or "", names.get(found.step or "", found.step or ""), found.reason


def _tried(wanted: AgentInput, prompt: str, model: ModelChoice) -> tuple[str, ModelChoice]:
    """The agent's own `prompt` and `model`, or what to try instead."""
    prompt = prompt if wanted.prompt is None else wanted.prompt
    if not prompt.strip() or len(prompt) > MAX_PROMPT_LENGTH:
        raise InvalidEvaluationError(f"A prompt must have between 1 and {MAX_PROMPT_LENGTH} characters.")
    model = wanted.model or model
    if not model.provider.strip() or not model.model.strip():
        raise InvalidEvaluationError("Choose a provider and a model for each variant.")
    return prompt, ModelChoice(model.provider.strip(), model.model.strip())


def _question_field(facts: WorkflowFacts, wanted: str | None, columns: Sequence[str]) -> str | None:
    """The Start field that takes the question; None for a chat message, or when the inputs of the cases fill every
    required field."""
    missing = [name for name in facts.required_fields if name not in columns]
    if wanted is None and (facts.takes_chat or (not missing and any(name in facts.fields for name in columns))):
        return None
    if not facts.text_fields:
        raise WorkflowTakesNoQuestionError
    chosen = wanted or (missing[0] if columns and len(missing) == 1 else facts.default_field)
    if chosen not in facts.text_fields:
        if columns and missing:
            raise WorkflowNeedsOtherInputsError(missing)
        raise QuestionFieldNeededError
    if others := [name for name in missing if name != chosen]:
        raise WorkflowNeedsOtherInputsError(others)
    return chosen


def _require_steps(checks: Sequence[Check], workflows: Sequence[WorkflowFacts]) -> None:
    known = {step.key for facts in workflows for step in facts.steps}
    for check in checks:
        if check.kind is CheckKind.STEP_GIVES and check.step not in known:
            raise InvalidEvaluationError(
                f"No chosen workflow has a step {check.step} that gives one value; a step inside a For each gives many."
            )


def _steps(workflows: Sequence[WorkflowFacts], named: Callable[[WorkflowFacts], Sequence[str]]) -> list[str]:
    """Step names, with the workflow's in front."""
    return list(dict.fromkeys(f"{facts.name}: {step}" for facts in workflows for step in named(facts)))


def _version_text(variant: Variant) -> str:
    if not isinstance(variant, WorkflowVariant):
        return ""
    return "draft" if variant.version is None else str(variant.version)


def _writable(cell: Any) -> Any:
    return _UNWRITABLE.sub("", cell)[:MAX_CELL_LENGTH] if isinstance(cell, str) else cell
