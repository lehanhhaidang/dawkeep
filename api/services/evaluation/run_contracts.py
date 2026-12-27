"""Records, ports, and errors of question sets and evaluations (spec P7-02)."""

from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, NewType, Protocol
from uuid import NAMESPACE_OID, UUID, uuid5

from enums.evaluation import (
    AnswerStatus,
    CheckKind,
    Compared,
    EvaluationStatus,
    MetricName,
    OutcomeBy,
    OutcomeState,
    QuestionFileProblem,
    QuestionKind,
    QuestionSetStatus,
    VariantKind,
)
from libs.caller import AppId, WorkspaceId
from services.chat.contracts import Owner
from services.evaluation.contracts import JudgeUsage, MetricProblem, ModelChoice, Verdict
from services.evaluation.parts import Part
from services.workflows.contracts import WorkflowId

QuestionSetId = NewType("QuestionSetId", UUID)
QuestionId = NewType("QuestionId", UUID)
EvaluationId = NewType("EvaluationId", UUID)
AnswerId = NewType("AnswerId", UUID)

MAX_VARIANTS = 4
MAX_NAME_LENGTH = 200
MAX_PROMPT_LENGTH = 100_000
MAX_CRITERIA = 5
REPEATS = (1, 3, 5, 10)
"""How often each question may be asked."""
MAX_EXPECTATIONS = 20
MAX_CRITERION_LENGTH = 500
MAX_INPUTS = 30
MAX_INPUT_LENGTH = 50_000


def conversation_scope(evaluation_id: EvaluationId) -> str:
    """Marks the conversations an evaluation makes, so they can be deleted with it."""
    return f"evaluation:{evaluation_id}"


# ---------- records ----------


@dataclass(frozen=True, slots=True)
class Expectations:
    """What checks without a judge look for in the answer to one question."""

    must_contain: tuple[str, ...] = ()
    documents: tuple[str, ...] = ()
    """Names of documents a search has to find."""
    label: str | None = None
    """What a chosen step of a workflow has to give."""


@dataclass(frozen=True, slots=True)
class Question:
    question: str
    expected_answer: str | None = None
    criterion: str | None = None
    """What the answer to this question has to meet, in one sentence."""
    expectations: Expectations = Expectations()
    inputs: Mapping[str, str] = field(default_factory=dict)
    """Values for the fields of a workflow's Start step, by name, as text."""


@dataclass(frozen=True, slots=True)
class QuestionSource:
    """What a generated question was written from. Still readable after the document is deleted."""

    kind: QuestionKind
    document_name: str
    passage: str


@dataclass(frozen=True, slots=True)
class StoredQuestion:
    id: QuestionId
    question: str
    expected_answer: str | None
    source: QuestionSource | None = None
    criterion: str | None = None
    expectations: Expectations = Expectations()
    inputs: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class GenerationProgress:
    wanted: int
    made: int
    skipped: int
    """Tries that gave no usable question."""
    usage: JudgeUsage
    error_code: str | None


@dataclass(frozen=True, slots=True)
class QuestionSet:
    id: QuestionSetId
    name: str
    questions: int
    with_expected_answer: int
    created_at: datetime
    status: QuestionSetStatus = QuestionSetStatus.READY
    generation: GenerationProgress | None = None
    """None for a set that was uploaded or written by hand."""
    with_criterion: int = 0


@dataclass(frozen=True, slots=True)
class AgentInput:
    """An agent, and what to try instead of what it runs with now; None keeps that part."""

    app_id: AppId
    prompt: str | None = None
    model: ModelChoice | None = None


@dataclass(frozen=True, slots=True)
class WorkflowInput:
    workflow_id: WorkflowId
    version: int | None = None
    """None for the draft."""
    question_field: str | None = None
    """The Start field that takes the question. None lets Dawkeep choose when there is only one way."""


@dataclass(frozen=True, slots=True)
class KnowledgeInput:
    """Search on its own, with the settings of a workflow's Knowledge step."""

    knowledge_base_ids: tuple[UUID, ...]
    method: str = "hybrid"
    top_k: int = 5
    score_threshold: float | None = None


type VariantInput = AgentInput | WorkflowInput | KnowledgeInput


@dataclass(frozen=True, slots=True)
class AgentVariant:
    """What an evaluation asks an agent with, copied when it started."""

    app_id: AppId
    name: str
    prompt: str
    model: ModelChoice

    @property
    def kind(self) -> VariantKind:
        return VariantKind.AGENT


@dataclass(frozen=True, slots=True)
class WorkflowVariant:
    """Its graph is in the variant's snapshot: it can be large, and lists do not need it."""

    workflow_id: WorkflowId
    name: str
    version: int | None
    """None for the draft."""
    question_field: str | None
    """None when the question arrives as a chat message."""

    @property
    def kind(self) -> VariantKind:
        return VariantKind.WORKFLOW


@dataclass(frozen=True, slots=True)
class KnowledgeVariant:
    knowledge_base_ids: tuple[UUID, ...]
    name: str
    """The names of its bases."""
    method: str
    top_k: int
    score_threshold: float | None

    @property
    def kind(self) -> VariantKind:
        return VariantKind.KNOWLEDGE


type Variant = AgentVariant | WorkflowVariant | KnowledgeVariant


def approach_id(variant: Variant) -> UUID:
    """What marks belong to: the agent or workflow whatever its version, or a search of the same bases."""
    if isinstance(variant, AgentVariant):
        return variant.app_id
    if isinstance(variant, WorkflowVariant):
        return variant.workflow_id
    return uuid5(NAMESPACE_OID, ",".join(sorted(map(str, variant.knowledge_base_ids))))


@dataclass(frozen=True, slots=True)
class Check:
    """A rule for every answer. Only what its kind uses is set; `services/evaluation/checks.py` says what that is."""

    kind: CheckKind
    text: str | None = None
    number: float | None = None
    schema: Mapping[str, Any] | None = None
    step: str | None = None
    path: str | None = None
    """Within the step's outputs, such as `structured.label`."""


@dataclass(frozen=True, slots=True)
class CheckResult:
    check: int
    """Index into the evaluation's checks."""
    passed: bool
    detail: str = ""
    """What was missing, or what was found instead."""


@dataclass(frozen=True, slots=True)
class Certainty:
    """Whether a variant's difference from the first one is clear or could be chance."""

    variant: int
    of: Compared
    key: str | int | None
    """The metric's name, or the index of the criterion or check; None for the criteria of single questions."""
    clear: bool
    low: float | None = None
    high: float | None = None
    """The 95% interval of a score's mean difference."""


@dataclass(frozen=True, slots=True)
class Outcome:
    """Whether an answer is good (spec EV-06, 3.3)."""

    state: OutcomeState
    by: OutcomeBy | None = None
    """None while a person has to look."""
    step: str | None = None
    """The part where a wrong one began to go wrong; None when nobody could say."""
    reason: str = ""


@dataclass(frozen=True, slots=True)
class OutcomeCounts:
    """Answers of one variant, without those that have no outcome yet."""

    good: int = 0
    wrong: int = 0
    review: int = 0


@dataclass(frozen=True, slots=True)
class EvaluationInput:
    question_set_id: QuestionSetId
    variants: tuple[VariantInput, ...]
    """The first is the baseline the others are compared with."""
    metrics: tuple[str, ...]
    judge: ModelChoice | None = None
    embedding: ModelChoice | None = None
    use_tools: bool = True
    """Only for agents."""
    criteria: tuple[str, ...] = ()
    """Checked on every answer, besides the criterion a question has of its own."""
    checks: tuple[Check, ...] = ()
    repeats: int = 1
    confirm_actions: bool = False
    """The admin knows that the workflows' writing steps really run, once per question."""
    same_meaning: bool = False
    """The judge compares an answer that needs a look with one marked good before."""
    first: int | None = None
    """Only this many cases, from the start of the set."""


@dataclass(frozen=True, slots=True)
class NewEvaluation:
    question_set: QuestionSet
    variants: tuple[Variant, ...]
    snapshots: tuple[Mapping[str, Any], ...]
    """Per variant: the graph of a workflow, and what it reads. Kept as JSON."""
    metrics: tuple[MetricName, ...]
    judge: ModelChoice | None
    embedding: ModelChoice | None
    use_tools: bool
    criteria: tuple[str, ...] = ()
    checks: tuple[Check, ...] = ()
    repeats: int = 1
    same_meaning: bool = False
    first: int | None = None


@dataclass(frozen=True, slots=True)
class Counts:
    waiting: int = 0
    """Not answered yet, the ones being answered included."""
    done: int = 0
    failed: int = 0

    @property
    def total(self) -> int:
        return self.waiting + self.done + self.failed


@dataclass(frozen=True, slots=True)
class Evaluation:
    id: EvaluationId
    question_set_name: str
    variants: tuple[Variant, ...]
    metrics: tuple[MetricName, ...]
    criteria: tuple[str, ...]
    judge: ModelChoice | None
    """Set whenever a metric or a criterion, also one of a single question, needs it."""
    embedding: ModelChoice | None
    use_tools: bool
    status: EvaluationStatus
    error_code: str | None
    counts: Counts
    judge_usage: JudgeUsage
    created_at: datetime
    finished_at: datetime | None
    checks: tuple[Check, ...] = ()
    repeats: int = 1
    certainty: tuple[Certainty, ...] = ()
    """Empty until every answer was made."""
    question_set_id: QuestionSetId | None = None
    """None when the set was deleted."""
    same_meaning: bool = False
    outcomes: tuple[OutcomeCounts, ...] = ()
    """One per variant."""


@dataclass(frozen=True, slots=True)
class ClaimedAnswer:
    """A question for one variant that this worker now answers."""

    id: AnswerId
    variant: int
    question: str
    expected_answer: str | None
    criterion: str | None = None
    workflow_run_id: UUID | None = None
    """The run that answers it, for a workflow. Chosen before the run exists, so a worker that dies in between leaves
    an id the next one can start."""
    asked_at: datetime | None = None
    expectations: Expectations = Expectations()
    inputs: Mapping[str, str] = field(default_factory=dict, hash=False)
    question_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AnswerResult:
    """What an answer became. `error_code` set means it failed and has no scores."""

    answer: str = ""
    contexts: tuple[str, ...] = ()
    documents: tuple[str, ...] = ()
    """The document of each passage in `contexts`."""
    steps: Mapping[str, str | None] | None = None
    """Values of workflow steps that a check looks at, by `step.path`; None for a step that did not run."""
    tools: tuple[str, ...] = ()
    """Names of the tools the agent called, in order."""
    checks: tuple[CheckResult, ...] = ()
    scores: Mapping[MetricName, float] | None = None
    problems: tuple[MetricProblem, ...] = ()
    verdicts: tuple[Verdict, ...] = ()
    error_code: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    parts: tuple[Part, ...] = ()
    """What each step gave, in order, and the answer last. Empty for answers from before they were kept."""
    outcome: Outcome | None = None


@dataclass(frozen=True, slots=True)
class StoredAnswer:
    id: AnswerId
    position: int
    """The question's place in its set, from 1."""
    variant: int
    question: str
    expected_answer: str | None
    status: AnswerStatus
    result: AnswerResult
    criterion: str | None = None
    workflow_run_id: UUID | None = None
    repeat: int = 1
    """Which time the question was asked, from 1."""
    expectations: Expectations = Expectations()
    inputs: Mapping[str, str] = field(default_factory=dict)
    question_id: UUID | None = None
    """The case in its set; None for old answers. The case may be gone."""


@dataclass(frozen=True, slots=True)
class StepFact:
    """A step whose values a check may look at: it runs at most once in a run."""

    key: str
    name: str
    paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WorkflowFacts:
    """What an admin and the checks need to know about a graph before it is asked anything."""

    name: str
    takes_chat: bool
    """The question arrives as a chat message; no field is needed."""
    text_fields: tuple[str, ...]
    """Start fields that can take the question."""
    required_fields: tuple[str, ...]
    writes: tuple[str, ...]
    """Names of steps that change something outside, those of sub-workflows included. A Reply is not one: it sends
    nothing in an evaluation."""
    waits: tuple[str, ...]
    """Names of steps that wait for a person."""
    steps: tuple[StepFact, ...] = ()
    fields: tuple[str, ...] = ()
    """Every Start field, for the columns of a file of cases."""

    @property
    def default_field(self) -> str | None:
        """The field that surely means the question: the only required text field, or the only text field."""
        wanted = [name for name in self.text_fields if name in self.required_fields] or list(self.text_fields)
        return wanted[0] if len(wanted) == 1 and not self.takes_chat else None


@dataclass(frozen=True, slots=True)
class WorkflowCopy:
    facts: WorkflowFacts
    graph: Mapping[str, Any]
    knowledge_base_ids: tuple[UUID, ...] = ()
    agent_ids: tuple[UUID, ...] = ()
    sub_workflows: tuple[Mapping[str, Any], ...] = field(default=())
    """`{id, name, version}`; they are fixed by version, so the graph is enough to run them again."""


@dataclass(frozen=True, slots=True)
class Page:
    """Which questions, with all their variants."""

    offset: int
    limit: int
    failed_criteria: bool = False
    """Only questions where an answer failed a criterion or a check; `offset` and `limit` count those."""


# ---------- errors ----------


class EvaluationsError(Exception):
    """`message` is safe to show to the admin."""

    message = "The request could not be completed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class QuestionSetNotFoundError(EvaluationsError):
    message = "This question set does not exist."


class QuestionSetNameTakenError(EvaluationsError):
    message = "A question set with this name already exists."


class QuestionNotFoundError(EvaluationsError):
    message = "This question is not in the question set any more."


class QuestionSetFullError(EvaluationsError):
    def __init__(self, max_questions: int) -> None:
        super().__init__(f"A question set can have at most {max_questions} questions.")


class QuestionSetEmptyError(EvaluationsError):
    message = "This question set has no questions yet."


class QuestionSetNotReadyError(EvaluationsError):
    message = "The questions of this set are not ready. Review the generated questions first."


class QuestionSetGeneratingError(EvaluationsError):
    message = "The questions of this set are still being generated. Stop it first."


class KnowledgeEmptyError(EvaluationsError):
    message = "The chosen documents have no passage that is long enough to ask about."


class InvalidQuestionFileError(EvaluationsError):
    """`reason` lets the Admin UI say what to change in its own language; `row` is the row of the file."""

    def __init__(self, reason: QuestionFileProblem, message: str, row: int | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.row = row


class EvaluationNotFoundError(EvaluationsError):
    message = "This evaluation does not exist."


class WorkflowTakesNoQuestionError(EvaluationsError):
    message = "This workflow takes neither chat messages nor a text field, so it cannot be asked a question."


class QuestionFieldNeededError(EvaluationsError):
    message = "Choose the field of the workflow that takes the question."


class WorkflowNeedsOtherInputsError(EvaluationsError):
    def __init__(self, fields: Sequence[str]) -> None:
        super().__init__(f"This workflow also needs {', '.join(fields)}. Add a column with that name to the cases.")


class WorkflowStepsError(EvaluationsError):
    """Invariant: `steps` is not empty."""

    def __init__(self, steps: Sequence[str]) -> None:
        super().__init__(f"{self.message} {', '.join(steps)}.")
        self.steps = tuple(steps)


class WorkflowWaitsForPersonError(WorkflowStepsError):
    message = "Nobody answers a workflow during an evaluation. These steps wait for a person:"


class ActionsNotConfirmedError(WorkflowStepsError):
    message = "These steps really run, once for every question. Confirm that first:"


class AnswerNotFoundError(EvaluationsError):
    message = "This answer does not exist."


class AnswerNotReadyError(EvaluationsError):
    message = "This answer is not ready, or was made before its steps were kept."


class StepNotInAnswerError(EvaluationsError):
    message = "That step did not run for this case."


class SetupGoneError(EvaluationsError):
    message = "The cases or the approach of this run were deleted, so it cannot run again."


class AnswerRunMissingError(Exception):
    """The workflow run was never started, or is gone."""


class AnswerNotStartedError(Exception):
    """This question cannot be asked; `code` goes to the answer."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class EvaluationAgentNotFoundError(EvaluationsError):
    message = "The chosen agent does not exist."


class EvaluationAgentNotReadyError(EvaluationsError):
    message = "The agent needs a published prompt and a model before it can be evaluated."


class InvalidEvaluationError(EvaluationsError):
    message = "Some settings of the evaluation are invalid."


class MissingExpectedAnswersError(EvaluationsError):
    message = "The chosen metrics compare with an expected answer, and this question set has none."


class MissingExpectationsError(EvaluationsError):
    def __init__(self, column: str) -> None:
        super().__init__(f"A chosen check reads the column {column}, and no question of this set has it.")
        self.column = column


class TooManyEvaluationsError(EvaluationsError):
    message = "Too many evaluations are running. Wait for one to end or stop one."


class EvaluationActiveError(EvaluationsError):
    message = "The evaluation is still running. Stop it first."


# ---------- ports ----------


class QuestionSetStore(Protocol):
    """Every call is scoped by `workspace_id`; another workspace's ids behave as missing."""

    def all(self, workspace_id: WorkspaceId) -> list[QuestionSet]:
        """Newest first."""
        ...

    def get(self, workspace_id: WorkspaceId, set_id: QuestionSetId) -> QuestionSet:
        """Raises `QuestionSetNotFoundError`."""
        ...

    def questions(self, workspace_id: WorkspaceId, set_id: QuestionSetId) -> list[StoredQuestion]: ...

    def create(self, workspace_id: WorkspaceId, name: str, questions: Sequence[Question]) -> QuestionSet:
        """Raises `QuestionSetNameTakenError`."""
        ...

    def rename(self, workspace_id: WorkspaceId, set_id: QuestionSetId, name: str) -> QuestionSet:
        """Raises `QuestionSetNotFoundError` or `QuestionSetNameTakenError`."""
        ...

    def add_question(
        self, workspace_id: WorkspaceId, set_id: QuestionSetId, question: Question, *, max_questions: int
    ) -> StoredQuestion:
        """At the end of the set.

        Raises `QuestionSetNotFoundError`, `QuestionSetGeneratingError`, or `QuestionSetFullError`."""
        ...

    def replace_question(
        self, workspace_id: WorkspaceId, set_id: QuestionSetId, question_id: QuestionId, question: Question
    ) -> StoredQuestion:
        """Raises `QuestionNotFoundError`."""
        ...

    def remove_question(self, workspace_id: WorkspaceId, set_id: QuestionSetId, question_id: QuestionId) -> None:
        """The others keep their order. Raises `QuestionNotFoundError`."""
        ...

    def delete(self, workspace_id: WorkspaceId, set_id: QuestionSetId) -> None:
        """Evaluations that used it keep their own copy.

        Raises `QuestionSetNotFoundError` or `QuestionSetGeneratingError`."""
        ...


class EvaluationStore(Protocol):
    """Every call is scoped by `workspace_id`; another workspace's ids behave as missing."""

    def channel(self, workspace_id: WorkspaceId, app_id: AppId) -> tuple[Owner, str]:
        """The agent's hidden `evaluation` channel, created on first use, and the agent's name.

        Raises `EvaluationAgentNotFoundError`.
        """
        ...

    def create(self, workspace_id: WorkspaceId, new: NewEvaluation, *, max_active: int) -> EvaluationId:
        """Copies the questions, once per variant. Raises `TooManyEvaluationsError`."""
        ...

    def newest(self, workspace_id: WorkspaceId, limit: int) -> list[Evaluation]:
        """Newest first."""
        ...

    def get(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> Evaluation:
        """Raises `EvaluationNotFoundError`."""
        ...

    def answers(
        self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, page: Page | None = None
    ) -> list[StoredAnswer]:
        """By question, then variant."""
        ...

    def scores(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> list[StoredAnswer]:
        """Every answer without its long texts; its own criterion is there."""
        ...

    def answer(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, answer_id: AnswerId) -> StoredAnswer:
        """With everything. Raises `EvaluationNotFoundError` or `AnswerNotFoundError`."""
        ...

    def earlier(self, workspace_id: WorkspaceId, evaluation: Evaluation) -> list[Evaluation]:
        """Runs on the same set that ended before this one started, newest first; a few are enough."""
        ...

    def settle(
        self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, found: Mapping[AnswerId, AnswerResult]
    ) -> None:
        """Store the outcome of these answers and what is known about their parts."""
        ...

    def resume(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, *, max_active: int) -> bool:
        """Set failed answers and the evaluation back to pending; False when nothing is left to answer.

        Raises `EvaluationNotFoundError`, `EvaluationActiveError`, or `TooManyEvaluationsError`.
        """
        ...

    def delete(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> None:
        """With its answers, conversations, and workflow runs.

        Raises `EvaluationNotFoundError` or `EvaluationActiveError`."""
        ...

    def claim(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, limit: int) -> list[ClaimedAnswer]:
        """Take the next answers of an active evaluation and mark it running. Those of a workflow become `asked`, with
        the id their run must get. Answers a dead worker left are taken again, at most twice. The caller holds the
        evaluation's `EvaluationLock`."""
        ...

    def asked(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> list[ClaimedAnswer]:
        """Answers that a workflow run gives, oldest first."""
        ...

    def release(
        self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, answers: Sequence[AnswerId] | None = None
    ) -> list[UUID]:
        """Set `asked` answers, these or all, back to pending; returns the ids of their runs."""
        ...

    def keep_certainty(
        self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, found: Sequence[Certainty]
    ) -> None: ...

    def snapshot(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, variant: int) -> Mapping[str, Any]:
        """Empty for an evaluation from before snapshots were kept. Raises `EvaluationNotFoundError`."""
        ...

    def save(
        self,
        workspace_id: WorkspaceId,
        evaluation_id: EvaluationId,
        results: Mapping[AnswerId, AnswerResult],
        usage: JudgeUsage,
    ) -> bool:
        """False, with nothing stored, for an evaluation that was deleted."""
        ...

    def finish(
        self,
        workspace_id: WorkspaceId,
        evaluation_id: EvaluationId,
        status: EvaluationStatus,
        error_code: str | None = None,
    ) -> None:
        """Only an active evaluation can end; others keep their status."""
        ...

    def forget_conversations(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> None:
        """Delete the conversations its answers were made in."""
        ...


class KnownResults(Protocol):
    """What people said about the results of a case (spec EV-06, 3.3). Scoped by `workspace_id`."""

    def of(
        self, workspace_id: WorkspaceId, approach_id: UUID, questions: Sequence[UUID]
    ) -> Mapping[UUID, Mapping[tuple[str, str], bool]]:
        """By case: good or wrong, by step and digest."""
        ...

    def good_answers(
        self, workspace_id: WorkspaceId, approach_id: UUID, questions: Sequence[UUID]
    ) -> Mapping[UUID, str]:
        """The answer marked good last, for each case that has one."""
        ...

    def good_values(self, workspace_id: WorkspaceId, approach_id: UUID, question_id: UUID) -> Mapping[str, str]:
        """The result marked good last, by step."""
        ...

    def remember(
        self,
        workspace_id: WorkspaceId,
        approach_id: UUID,
        question_id: UUID,
        found: Mapping[tuple[str, str], bool],
        values: Mapping[tuple[str, str], str],
    ) -> None:
        """A newer word about the same result replaces the older one. Does nothing for a case that is gone."""
        ...


class EvaluationLock(Protocol):
    def hold(self, evaluation_id: EvaluationId) -> AbstractContextManager[bool]:
        """Whether this worker now holds the evaluation. Expires on its own after the worker died."""
        ...


class EvaluationQueue(Protocol):
    def enqueue(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId) -> None:
        """Go on as soon as a worker is free."""
        ...

    def enqueue_later(self, workspace_id: WorkspaceId, evaluation_id: EvaluationId, seconds: int) -> None:
        """Look again after a while: only workflow runs are left to wait for."""
        ...


class WorkflowAnswers(Protocol):
    """Workflows as an evaluation asks them. Nothing they reply reaches a person."""

    def copy(self, workspace_id: WorkspaceId, workflow_id: WorkflowId, version: int | None) -> WorkflowCopy:
        """A version, or the draft. Raises a `WorkflowsError` when it is missing or could not be published."""
        ...

    def begin(
        self, workspace_id: WorkspaceId, variant: WorkflowVariant, graph: Mapping[str, Any], item: ClaimedAnswer
    ) -> bool:
        """Queue the run `item.workflow_run_id`; the same id again starts nothing. False when the workflow's queue is
        full, so the question has to wait. Raises `AnswerNotStartedError`."""
        ...

    def result(self, workspace_id: WorkspaceId, run_id: UUID, values: Sequence[str] = ()) -> AnswerResult | None:
        """None while it runs. `values` are the `step.path` to report. Raises `AnswerRunMissingError`."""
        ...

    def stop(self, workspace_id: WorkspaceId, run_id: UUID) -> None:
        """Does nothing when it ended or never was."""
        ...

    def published(self, workspace_id: WorkspaceId, workflow_id: WorkflowId) -> int | None:
        """Its newest published version. Raises a `WorkflowsError` when it is gone."""
        ...


class SnapshotSource(Protocol):
    """What a variant reads and how, as JSON for the record. Scoped by `workspace_id`; ids that are gone are left
    out."""

    def agent(self, workspace_id: WorkspaceId, app_id: UUID) -> Mapping[str, Any]:
        """Its name, prompt version, model, retrieval settings, tools, and knowledge bases."""
        ...

    def knowledge_bases(self, workspace_id: WorkspaceId, ids: Sequence[UUID]) -> list[Mapping[str, Any]]:
        """Chunking, embedding model, and number of ready documents of each."""
        ...
