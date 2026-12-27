"""Question sets and evaluations of agents (specs P7-02, P7-05a, P7-09, and P7-10)."""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status
from pydantic import BaseModel, Field

from controllers.body_limits import UPLOAD_BODY_BYTES
from controllers.console.admission import AdminDep
from enums.evaluation import (
    AnswerStatus,
    CheckKind,
    EvaluationStatus,
    MetricGroup,
    MetricName,
    OutcomeBy,
    OutcomeState,
    PartProblem,
    PartState,
    QuestionKind,
    QuestionSetStatus,
    ScoreProblem,
    SignalCode,
    VariantKind,
    WarningCode,
)
from enums.knowledge import RetrievalMethod
from extensions.dependencies import ServicesDep
from libs.caller import AppId
from services.chat.service import MAX_QUESTION_LENGTH
from services.evaluation.board import part_states
from services.evaluation.checks import MAX_CHECK_TEXT, MAX_CHECKS
from services.evaluation.contracts import ModelChoice
from services.evaluation.generation_contracts import GenerationInput
from services.evaluation.handoff import MAX_NOTE, HandoffInput, archive
from services.evaluation.outcomes import Mark
from services.evaluation.question_files import MAX_ANSWER_LENGTH, MAX_FILE_BYTES
from services.evaluation.review import Board, Looked
from services.evaluation.run_contracts import (
    MAX_CRITERIA,
    MAX_CRITERION_LENGTH,
    MAX_EXPECTATIONS,
    MAX_INPUT_LENGTH,
    MAX_INPUTS,
    MAX_NAME_LENGTH,
    MAX_PROMPT_LENGTH,
    MAX_VARIANTS,
    REPEATS,
    AgentInput,
    AgentVariant,
    AnswerId,
    Certainty,
    Check,
    Evaluation,
    EvaluationId,
    EvaluationInput,
    Expectations,
    KnowledgeInput,
    KnowledgeVariant,
    Page,
    Question,
    QuestionId,
    QuestionSet,
    QuestionSetId,
    StoredAnswer,
    StoredQuestion,
    Variant,
    WorkflowInput,
    WorkflowVariant,
)
from services.evaluation.summary import EvaluationSummary, VerdictComparison, VerdictCount
from services.knowledge.app_knowledge import MAX_KNOWLEDGE_BASES_PER_APP
from services.knowledge.contracts import DocumentId, KnowledgeBaseId
from services.knowledge.validation import MAX_TOP_K
from services.workflows.contracts import WorkflowId

router = APIRouter(prefix="/console/api/evaluation", tags=["evaluation"])

MAX_CHOSEN_DOCUMENTS = 200
SHOWN_QUESTION = 300
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


type InputName = Annotated[str, Field(min_length=1, max_length=MAX_NAME_LENGTH)]
type InputText = Annotated[str, Field(max_length=MAX_INPUT_LENGTH)]
type ExpectedText = Annotated[str, Field(max_length=MAX_CRITERION_LENGTH)]


class EvaluationModelBody(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=200)

    def choice(self) -> ModelChoice:
        return ModelChoice(self.provider, self.model)

    @classmethod
    def of(cls, choice: ModelChoice | None) -> Self | None:
        return cls(provider=choice.provider, model=choice.model) if choice else None


class MetricResponse(BaseModel):
    name: MetricName
    group: MetricGroup
    needs_contexts: bool
    needs_expected_answer: bool
    needs_judge: bool
    needs_embedding: bool
    judge_calls: int = Field(description="About how many judge calls one answer takes.")


class GenerationResponse(BaseModel):
    wanted: int
    made: int
    skipped: int = Field(description="Tries that gave no usable question.")
    requests: int
    input_tokens: int
    output_tokens: int
    error_code: str | None


class QuestionSetResponse(BaseModel):
    id: UUID
    name: str
    questions: int
    with_expected_answer: int
    with_criterion: int
    created_at: datetime
    status: QuestionSetStatus = Field(description="An evaluation can only use a set that is `ready`.")
    generation: GenerationResponse | None = Field(description="Set when the questions were generated from documents.")


class UploadedQuestionSetResponse(QuestionSetResponse):
    input_columns: list[str] = Field(description="Columns that fill the Start fields of a workflow with that name.")


class QuestionSetNameBody(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class QuestionBody(BaseModel):
    question: str = Field(default="", max_length=MAX_QUESTION_LENGTH, description="May be empty when there are inputs.")
    inputs: dict[InputName, InputText] = Field(
        default={}, max_length=MAX_INPUTS, description="Values for the Start fields of a workflow, by name."
    )
    expected_answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)
    criterion: str | None = Field(
        default=None, max_length=MAX_CRITERION_LENGTH, description="What the answer has to meet, in one sentence."
    )
    must_contain: list[ExpectedText] = Field(
        default=[], max_length=MAX_EXPECTATIONS, description="Texts the answer has to contain."
    )
    expected_documents: list[ExpectedText] = Field(
        default=[], max_length=MAX_EXPECTATIONS, description="Names of documents a search has to find."
    )
    expected_label: str | None = Field(
        default=None, max_length=MAX_CRITERION_LENGTH, description="What a chosen step of a workflow has to give."
    )

    def question_text(self) -> Question:
        wanted = Expectations(tuple(self.must_contain), tuple(self.expected_documents), self.expected_label)
        return Question(self.question, self.expected_answer, self.criterion, wanted, self.inputs)


class GenerateQuestionsBody(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    app_id: UUID
    knowledge_base_ids: list[UUID] = Field(min_length=1, max_length=MAX_KNOWLEDGE_BASES_PER_APP)
    document_ids: list[UUID] | None = Field(
        default=None, min_length=1, max_length=MAX_CHOSEN_DOCUMENTS, description="None takes every document."
    )
    questions: int = Field(ge=1)
    kinds: list[QuestionKind] = Field(min_length=1, max_length=len(QuestionKind))
    model: EvaluationModelBody


class QuestionSourceResponse(BaseModel):
    kind: QuestionKind
    document_name: str
    passage: str


class QuestionResponse(BaseModel):
    id: UUID
    question: str
    inputs: dict[str, str]
    expected_answer: str | None
    criterion: str | None
    must_contain: list[str]
    expected_documents: list[str]
    expected_label: str | None
    source: QuestionSourceResponse | None = Field(description="What a generated question was written from.")

    @classmethod
    def of(cls, record: StoredQuestion) -> Self:
        source = None
        if record.source is not None:
            source = QuestionSourceResponse(
                kind=record.source.kind, document_name=record.source.document_name, passage=record.source.passage
            )
        return cls(
            id=record.id,
            question=record.question,
            inputs=dict(record.inputs),
            expected_answer=record.expected_answer,
            criterion=record.criterion,
            **_expectations(record.expectations),
            source=source,
        )


class QuestionSetDetailResponse(QuestionSetResponse):
    input_columns: list[str] = Field(description="Every input that a case has.")
    items: list[QuestionResponse]


class AgentVariantBody(BaseModel):
    kind: Literal[VariantKind.AGENT]
    app_id: UUID
    prompt: str | None = Field(
        default=None, max_length=MAX_PROMPT_LENGTH, description="None uses the agent's published prompt."
    )
    model: EvaluationModelBody | None = Field(default=None, description="None uses the agent's model.")

    def wanted(self) -> AgentInput:
        return AgentInput(AppId(self.app_id), self.prompt, self.model.choice() if self.model else None)


class WorkflowVariantBody(BaseModel):
    kind: Literal[VariantKind.WORKFLOW]
    workflow_id: UUID
    version: int | None = Field(default=None, ge=1, description="None uses the draft.")
    question_field: str | None = Field(
        default=None, max_length=200, description="The Start field that takes the question. None: a chat message."
    )

    def wanted(self) -> WorkflowInput:
        return WorkflowInput(WorkflowId(self.workflow_id), self.version, self.question_field)


class KnowledgeVariantBody(BaseModel):
    """Search on its own: no answer is written."""

    kind: Literal[VariantKind.KNOWLEDGE]
    knowledge_base_ids: list[UUID] = Field(min_length=1, max_length=MAX_KNOWLEDGE_BASES_PER_APP)
    method: RetrievalMethod = RetrievalMethod.HYBRID
    top_k: int = Field(default=5, ge=1, le=MAX_TOP_K)
    score_threshold: float | None = Field(default=None, ge=0, le=1)

    def wanted(self) -> KnowledgeInput:
        return KnowledgeInput(tuple(self.knowledge_base_ids), self.method.value, self.top_k, self.score_threshold)


class CheckBody(BaseModel):
    """A rule for every answer, without a judge. Only what its kind uses counts."""

    kind: CheckKind
    text: str | None = Field(default=None, max_length=MAX_CHECK_TEXT, description="For `contains`, `not_contains`.")
    number: float | None = Field(default=None, gt=0, description="For `max_seconds`, `max_tokens`.")
    json_schema: dict[str, Any] | None = Field(default=None, description="For `json`. None accepts any JSON.")
    step: str | None = Field(default=None, max_length=40, description="For `step_gives`: the step's key.")
    path: str | None = Field(default=None, max_length=MAX_CHECK_TEXT, description="For `step_gives`: its value.")

    def check(self) -> Check:
        return Check(self.kind, self.text, self.number, self.json_schema, self.step, self.path)

    @classmethod
    def of(cls, check: Check) -> Self:
        schema = dict(check.schema) if check.schema is not None else None
        return cls(
            kind=check.kind, text=check.text, number=check.number, json_schema=schema, step=check.step, path=check.path
        )


class StartEvaluationBody(BaseModel):
    question_set_id: UUID
    variants: list[
        Annotated[AgentVariantBody | WorkflowVariantBody | KnowledgeVariantBody, Field(discriminator="kind")]
    ] = Field(min_length=1, max_length=MAX_VARIANTS, description="The first is the baseline of the comparison.")
    metrics: list[MetricName] = Field(description="May be empty: a person can mark the answers.")
    criteria: list[str] = Field(
        default=[],
        description=f"Checked on every answer: up to {MAX_CRITERIA}, of {MAX_CRITERION_LENGTH} characters at most.",
    )
    checks: list[CheckBody] = Field(default=[], max_length=MAX_CHECKS)
    repeats: int = Field(default=1, description=f"How often each question is asked: {REPEATS}.")
    judge: EvaluationModelBody | None = None
    embedding: EvaluationModelBody | None = None
    use_tools: bool = Field(
        default=True, description="The agents' tools really run. False keeps only reading the knowledge."
    )
    confirm_actions: bool = Field(
        default=False, description="The writing steps of the workflows really run, once per question."
    )
    same_meaning: bool = Field(
        default=False, description="The judge compares an answer that needs a look with one marked good before."
    )
    first: int | None = Field(default=None, ge=1, description="Only this many cases from the start of the set.")

    def wanted(self) -> EvaluationInput:
        return EvaluationInput(
            question_set_id=QuestionSetId(self.question_set_id),
            variants=tuple(variant.wanted() for variant in self.variants),
            metrics=tuple(self.metrics),
            judge=self.judge.choice() if self.judge else None,
            embedding=self.embedding.choice() if self.embedding else None,
            use_tools=self.use_tools,
            criteria=tuple(self.criteria),
            confirm_actions=self.confirm_actions,
            checks=tuple(check.check() for check in self.checks),
            repeats=self.repeats,
            same_meaning=self.same_meaning,
            first=self.first,
        )


class RunAgainBody(BaseModel):
    confirm_actions: bool = False
    first: int | None = Field(default=None, ge=1, description="Only this many cases from the start of the set.")


class SetupWarningResponse(BaseModel):
    code: WarningCode
    variant: int | None = Field(description="Index into the variants; null when it is about all of them.")
    names: list[str] = Field(description="Tools, knowledge bases, columns, models, or numbers of passages.")


class StepFactResponse(BaseModel):
    key: str
    name: str
    paths: list[str] = Field(description="Its values that a check can look at.")


class WorkflowFactsResponse(BaseModel):
    """What to know about a workflow before it is asked anything."""

    takes_chat: bool = Field(description="The question arrives as a chat message; no field is needed.")
    fields: list[str] = Field(description="Every Start field. A column of the cases with that name fills it.")
    text_fields: list[str] = Field(description="Start fields that can take the question.")
    default_field: str | None
    required_fields: list[str]
    writes: list[str] = Field(description="Steps that change something outside, once per question.")
    waits: list[str] = Field(description="Steps that wait for a person. With any, it cannot be evaluated.")
    steps: list[StepFactResponse] = Field(description="Steps that run at most once in a run.")


class ApproachResponse(BaseModel):
    """What a variant asks. Its agent, workflow, or knowledge bases may be deleted by now."""

    kind: VariantKind
    id: UUID | None = Field(description="Null for a search, which may cover several knowledge bases.")
    name: str
    version: int | None = Field(description="Of a workflow; null for its draft and for an agent.")
    model: EvaluationModelBody | None = Field(description="Of an agent.")
    method: RetrievalMethod | None = Field(default=None, description="Of a search.")
    top_k: int | None = Field(default=None, description="Of a search.")


class OutcomeCountsResponse(BaseModel):
    """Answers of one variant. Those without an outcome yet are in none."""

    good: int
    wrong: int
    review: int = Field(description="A person has to look.")


class EvaluationResponse(BaseModel):
    id: UUID
    question_set_id: UUID | None = Field(description="Null when the set was deleted; it cannot run again then.")
    question_set_name: str
    outcomes: list[OutcomeCountsResponse] = Field(description="One per variant, in order.")
    approaches: list[ApproachResponse] = Field(description="One per variant, in order.")
    metrics: list[MetricName]
    status: EvaluationStatus
    error_code: str | None
    answers: int
    done: int
    failed: int
    created_at: datetime
    finished_at: datetime | None


class MetricMeanResponse(BaseModel):
    metric: MetricName
    mean: float | None
    scored: int
    spread: float | None = Field(description="Mean standard deviation between repeats of a question.")


class VerdictCountResponse(BaseModel):
    criterion: int | None = Field(
        description="Index into `criteria` or `checks`; null sums the criteria of single questions."
    )
    passed: int
    judged: int
    steady: float | None = Field(description="Share of questions whose repeats all passed or all failed.")

    @classmethod
    def of(cls, count: VerdictCount) -> Self:
        return cls(criterion=count.criterion, passed=count.passed, judged=count.judged, steady=count.steady)


class CertaintyResponse(BaseModel):
    clear: bool = Field(description="False when the difference could be chance.")
    low: float | None = Field(description="Of the 95% interval of a score's mean difference.")
    high: float | None

    @classmethod
    def of(cls, found: Certainty | None) -> Self | None:
        return None if found is None else cls(clear=found.clear, low=found.low, high=found.high)


class VariantSummaryResponse(BaseModel):
    approach: ApproachResponse
    prompt: str | None = Field(description="Of an agent.")
    means: list[MetricMeanResponse]
    verdicts: list[VerdictCountResponse]
    checks: list[VerdictCountResponse] = Field(description="One per check, in order.")
    answered: int
    failed: int
    input_tokens: int
    output_tokens: int
    mean_latency_ms: int | None


class MetricComparisonResponse(BaseModel):
    """A variant against the first, over questions where both have the score."""

    variant: int = Field(description="Index into `variants`.")
    metric: MetricName
    compared: int
    difference: float | None
    better: int
    worse: int
    same: int
    certainty: CertaintyResponse | None = Field(description="Null until every answer was made.")


class VerdictComparisonResponse(BaseModel):
    """A variant against the first, over questions judged for both. With repeats, a question is better when more of
    its answers passed."""

    variant: int = Field(description="Index into `variants`.")
    criterion: int | None = Field(
        description="Index into `criteria` or `checks`; null sums the criteria of single questions."
    )
    compared: int
    better: int
    worse: int
    same: int
    certainty: CertaintyResponse | None = Field(description="Null until every answer was made.")

    @classmethod
    def of(cls, found: VerdictComparison) -> Self:
        return cls(
            variant=found.variant,
            criterion=found.criterion,
            compared=found.compared,
            better=found.better,
            worse=found.worse,
            same=found.same,
            certainty=CertaintyResponse.of(found.certainty),
        )


class EvaluationDetailResponse(EvaluationResponse):
    criteria: list[str]
    variants: list[VariantSummaryResponse]
    comparison: list[MetricComparisonResponse]
    criteria_comparison: list[VerdictComparisonResponse]
    checks: list[CheckBody]
    checks_comparison: list[VerdictComparisonResponse]
    repeats: int
    failed_criteria: int = Field(description="Questions where an answer failed a criterion or a check.")
    judge: EvaluationModelBody | None
    embedding: EvaluationModelBody | None
    use_tools: bool
    judge_requests: int
    judge_input_tokens: int
    judge_output_tokens: int


class MetricProblemResponse(BaseModel):
    metric: MetricName
    problem: ScoreProblem


class VerdictResponse(BaseModel):
    criterion: int | None = Field(description="Index into the evaluation's `criteria`; null is the question's own.")
    passed: bool | None = Field(description="Null when it could not be judged.")
    reason: str
    problem: ScoreProblem | None


class CheckResultResponse(BaseModel):
    check: int = Field(description="Index into the evaluation's `checks`.")
    passed: bool
    detail: str = Field(description="What was missing, or what was found instead.")


class EvaluationAnswerResponse(BaseModel):
    variant: int
    repeat: int = Field(description="Which time the question was asked, from 1.")
    status: AnswerStatus
    answer: str
    contexts: list[str]
    documents: list[str] = Field(description="The document of each passage; empty for old evaluations.")
    tools: list[str]
    scores: dict[MetricName, float]
    problems: list[MetricProblemResponse]
    verdicts: list[VerdictResponse]
    checks: list[CheckResultResponse] = Field(description="Without those that do not apply to this answer.")
    error_code: str | None
    input_tokens: int
    output_tokens: int
    latency_ms: int
    workflow_run_id: UUID | None = Field(description="The run that gave it. Runs are forgotten after a while.")


class EvaluationRowsQuery(BaseModel):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    failed_criteria: bool = Field(
        default=False, description="Only questions where an answer failed a criterion; the offset counts those."
    )


class EvaluationRowResponse(BaseModel):
    position: int
    question: str
    expected_answer: str | None
    criterion: str | None
    must_contain: list[str]
    expected_documents: list[str]
    expected_label: str | None
    answers: list[EvaluationAnswerResponse] = Field(description="By variant, then by repeat.")


class StepCountResponse(BaseModel):
    key: str = Field(description="`$answer` for the answer, `$tools` for the calls of an agent.")
    name: str = Field(description="Empty for the answer and the calls of an agent.")
    kind: str
    reached: int = Field(description="Answers in which it ran.")
    good: int
    broken: int = Field(description="Answers that began to go wrong here.")


class SignalResponse(BaseModel):
    code: SignalCode
    step: str
    name: str
    positions: list[int] = Field(description="The cases it was seen in.")


class SinceLastResponse(BaseModel):
    evaluation_id: UUID
    created_at: datetime
    better: list[int] = Field(description="Cases that were wrong and are good now.")
    broke: list[int]
    still_wrong: list[int]


class VariantBoardResponse(BaseModel):
    approach: ApproachResponse
    good: int = Field(description="Cases. With repeats, one wrong answer makes the case wrong.")
    wrong: int
    review: int
    steps: list[StepCountResponse]
    signals: list[SignalResponse]
    since_last: SinceLastResponse | None


class BoardPartResponse(BaseModel):
    key: str
    state: PartState


class BoardAnswerResponse(BaseModel):
    id: UUID
    position: int
    question: str = Field(description="Its beginning.")
    variant: int
    repeat: int
    status: AnswerStatus
    outcome: OutcomeState | None
    decided_by: OutcomeBy | None
    step: str | None = Field(description="Where it began to go wrong.")
    parts: list[BoardPartResponse]


class BoardResponse(BaseModel):
    variants: list[VariantBoardResponse]
    answers: list[BoardAnswerResponse] = Field(description="By case, then variant, then repeat.")


class AnswerPartResponse(BaseModel):
    key: str
    name: str
    kind: str
    value: str
    state: PartState
    problem: PartProblem | None
    good_before: str | None = Field(description="What was marked good last for this case, when it is not the same.")


class LookedAnswerResponse(BaseModel):
    id: UUID
    position: int
    variant: int
    repeat: int
    question: str
    inputs: dict[str, str]
    expected_answer: str | None
    outcome: OutcomeState | None
    decided_by: OutcomeBy | None
    step: str | None
    reason: str
    parts: list[AnswerPartResponse]
    workflow_run_id: UUID | None


class MarkBody(BaseModel):
    good: bool
    step: str | None = Field(
        default=None, max_length=64, description="Where a wrong one began to go wrong; null when not sure."
    )


class HandoffBody(BaseModel):
    variant: int = Field(ge=0, lt=MAX_VARIANTS, description="Index of the variant to hand over.")
    problem: str = Field(default="", max_length=MAX_NOTE, description="What the product is for.")
    rejected: str = Field(default="", max_length=MAX_NOTE, description="Why the other variants were not chosen.")
    needs: str = Field(default="", max_length=MAX_NOTE, description="What the product needs that Dawkeep cannot do.")
    with_questions: bool = Field(default=False, description="Questions may hold names of real people.")

    def wanted(self) -> HandoffInput:
        return HandoffInput(self.variant, self.problem, self.rejected, self.needs, self.with_questions)


class HandoffFileResponse(BaseModel):
    path: str
    content: str


@router.get("/metrics", response_model=list[MetricResponse])
def list_evaluation_metrics(_: AdminDep, services: ServicesDep) -> list[MetricResponse]:
    return [
        MetricResponse(
            name=m.name,
            group=m.group,
            needs_contexts=m.needs_contexts,
            needs_expected_answer=m.needs_expected_answer,
            needs_judge=m.needs_judge,
            needs_embedding=m.needs_embedding,
            judge_calls=m.judge_calls,
        )
        for m in services.evaluation.metrics()
    ]


@router.get("/template", response_class=Response)
def download_question_set_template(_: AdminDep, services: ServicesDep) -> Response:
    return _workbook(services.question_sets.template(), "questions.xlsx")


@router.get("/question-sets", response_model=list[QuestionSetResponse])
def list_question_sets(caller: AdminDep, services: ServicesDep) -> list[QuestionSetResponse]:
    return [QuestionSetResponse(**_question_set(s)) for s in services.question_sets.all(caller)]


@router.post(
    "/question-sets",
    response_model=UploadedQuestionSetResponse,
    status_code=status.HTTP_201_CREATED,
    max_body_size=UPLOAD_BODY_BYTES,
)
def upload_question_set(
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form(min_length=1, max_length=MAX_NAME_LENGTH)],
    caller: AdminDep,
    services: ServicesDep,
) -> UploadedQuestionSetResponse:
    """An `.xlsx` or `.csv` file with a `question` column and optional `expected_answer` and `criteria` columns."""
    data = file.file.read(MAX_FILE_BYTES + 1)
    created, inputs = services.question_sets.upload(caller, name, file.filename or "", data)
    return UploadedQuestionSetResponse(**_question_set(created), input_columns=list(inputs))


@router.post("/question-sets/empty", response_model=QuestionSetResponse, status_code=status.HTTP_201_CREATED)
def create_empty_question_set(
    body: QuestionSetNameBody, caller: AdminDep, services: ServicesDep
) -> QuestionSetResponse:
    """A set to write questions into."""
    return QuestionSetResponse(**_question_set(services.question_sets.create_empty(caller, body.name)))


@router.post("/question-sets/generate", response_model=QuestionSetResponse, status_code=status.HTTP_202_ACCEPTED)
def generate_question_set(body: GenerateQuestionsBody, caller: AdminDep, services: ServicesDep) -> QuestionSetResponse:
    """Writes questions from the agent's documents in the background: two model calls a question, at most three."""
    wanted = GenerationInput(
        name=body.name,
        app_id=AppId(body.app_id),
        knowledge_base_ids=tuple(KnowledgeBaseId(i) for i in body.knowledge_base_ids),
        questions=body.questions,
        kinds=tuple(body.kinds),
        model=body.model.choice(),
        document_ids=None if body.document_ids is None else tuple(DocumentId(i) for i in body.document_ids),
    )
    return QuestionSetResponse(**_question_set(services.question_generation.start(caller, wanted)))


@router.post("/question-sets/{set_id}/stop", response_model=QuestionSetResponse)
def stop_generating_questions(set_id: UUID, caller: AdminDep, services: ServicesDep) -> QuestionSetResponse:
    """The questions so far stay, to be reviewed."""
    return QuestionSetResponse(**_question_set(services.question_generation.stop(caller, QuestionSetId(set_id))))


@router.post("/question-sets/{set_id}/accept", response_model=QuestionSetResponse)
def accept_question_set(set_id: UUID, caller: AdminDep, services: ServicesDep) -> QuestionSetResponse:
    """The generated questions were reviewed: evaluations may use them."""
    return QuestionSetResponse(**_question_set(services.question_generation.accept(caller, QuestionSetId(set_id))))


@router.get("/question-sets/{set_id}", response_model=QuestionSetDetailResponse)
def get_question_set(set_id: UUID, caller: AdminDep, services: ServicesDep) -> QuestionSetDetailResponse:
    found, questions = services.question_sets.get(caller, QuestionSetId(set_id))
    columns = list(dict.fromkeys(name for q in questions for name in q.inputs))
    items = [QuestionResponse.of(q) for q in questions]
    return QuestionSetDetailResponse(**_question_set(found), input_columns=columns, items=items)


@router.patch("/question-sets/{set_id}", response_model=QuestionSetResponse)
def rename_question_set(
    set_id: UUID, body: QuestionSetNameBody, caller: AdminDep, services: ServicesDep
) -> QuestionSetResponse:
    renamed = services.question_sets.rename(caller, QuestionSetId(set_id), body.name)
    return QuestionSetResponse(**_question_set(renamed))


@router.post("/question-sets/{set_id}/questions", response_model=QuestionResponse, status_code=status.HTTP_201_CREATED)
def add_question(set_id: UUID, body: QuestionBody, caller: AdminDep, services: ServicesDep) -> QuestionResponse:
    """At the end of the set."""
    added = services.question_sets.add_question(caller, QuestionSetId(set_id), body.question_text())
    return QuestionResponse.of(added)


@router.patch("/question-sets/{set_id}/questions/{question_id}", response_model=QuestionResponse)
def replace_question(
    set_id: UUID, question_id: UUID, body: QuestionBody, caller: AdminDep, services: ServicesDep
) -> QuestionResponse:
    """Replaces every text; without `expected_answer` or `criterion` the question has none."""
    replaced = services.question_sets.replace_question(
        caller, QuestionSetId(set_id), QuestionId(question_id), body.question_text()
    )
    return QuestionResponse.of(replaced)


@router.delete("/question-sets/{set_id}/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_question(set_id: UUID, question_id: UUID, caller: AdminDep, services: ServicesDep) -> None:
    services.question_sets.remove_question(caller, QuestionSetId(set_id), QuestionId(question_id))


@router.delete("/question-sets/{set_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question_set(set_id: UUID, caller: AdminDep, services: ServicesDep) -> None:
    """Evaluations that used it keep their own copy of the questions."""
    services.question_sets.delete(caller, QuestionSetId(set_id))


@router.get("/runs", response_model=list[EvaluationResponse])
def list_evaluations(caller: AdminDep, services: ServicesDep) -> list[EvaluationResponse]:
    return [EvaluationResponse(**_evaluation(e)) for e in services.evaluation_runs.all(caller)]


@router.post("/runs", response_model=EvaluationResponse, status_code=status.HTTP_201_CREATED)
def start_evaluation(body: StartEvaluationBody, caller: AdminDep, services: ServicesDep) -> EvaluationResponse:
    """Asks every variant every question in the background, then decides about each answer."""
    return EvaluationResponse(**_evaluation(services.evaluation_runs.start(caller, body.wanted())))


@router.get("/workflows/{workflow_id}", response_model=WorkflowFactsResponse)
def check_evaluation_workflow(
    workflow_id: UUID,
    caller: AdminDep,
    services: ServicesDep,
    version: Annotated[int | None, Query(ge=1, description="None checks the draft.")] = None,
) -> WorkflowFactsResponse:
    """What an evaluation of this workflow needs to know, and what it would do. Starts nothing."""
    facts = services.evaluation_runs.workflow(caller, WorkflowId(workflow_id), version)
    return WorkflowFactsResponse(
        takes_chat=facts.takes_chat,
        fields=list(facts.fields),
        text_fields=list(facts.text_fields),
        default_field=facts.default_field,
        required_fields=list(facts.required_fields),
        writes=list(facts.writes),
        waits=list(facts.waits),
        steps=[StepFactResponse(key=s.key, name=s.name, paths=list(s.paths)) for s in facts.steps],
    )


@router.post("/runs/preview", response_model=list[SetupWarningResponse])
def preview_evaluation(
    body: StartEvaluationBody, caller: AdminDep, services: ServicesDep
) -> list[SetupWarningResponse]:
    """What is probably wrong with this setup. Starts nothing and calls no model."""
    found = services.evaluation_runs.preview(caller, body.wanted())
    return [SetupWarningResponse(code=w.code, variant=w.variant, names=list(w.names)) for w in found]


@router.get("/workflows/{workflow_id}/template", response_class=Response)
def download_workflow_cases_template(
    workflow_id: UUID,
    caller: AdminDep,
    services: ServicesDep,
    version: Annotated[int | None, Query(ge=1, description="None reads the draft.")] = None,
) -> Response:
    """A file of cases with a column for every Start field."""
    return _workbook(services.evaluation_runs.template(caller, WorkflowId(workflow_id), version), "cases.xlsx")


@router.post("/runs/{evaluation_id}/again", response_model=EvaluationResponse, status_code=status.HTTP_201_CREATED)
def run_evaluation_again(
    evaluation_id: UUID, body: RunAgainBody, caller: AdminDep, services: ServicesDep
) -> EvaluationResponse:
    """The same setup with the agent or workflow as it is now."""
    started = services.evaluation_runs.again(
        caller, EvaluationId(evaluation_id), confirm_actions=body.confirm_actions, first=body.first
    )
    return EvaluationResponse(**_evaluation(started))


@router.get("/runs/{evaluation_id}/board", response_model=BoardResponse)
def get_evaluation_board(evaluation_id: UUID, caller: AdminDep, services: ServicesDep) -> BoardResponse:
    """Where each approach goes wrong, what looks strange, and what changed since its last run."""
    return _board(services.evaluation_reviews.board(caller, EvaluationId(evaluation_id)))


@router.get("/runs/{evaluation_id}/answers/{answer_id}", response_model=LookedAnswerResponse)
def get_evaluation_answer(
    evaluation_id: UUID, answer_id: UUID, caller: AdminDep, services: ServicesDep
) -> LookedAnswerResponse:
    """One answer with what every step gave."""
    return _looked(services.evaluation_reviews.look(caller, EvaluationId(evaluation_id), AnswerId(answer_id)))


@router.put("/runs/{evaluation_id}/answers/{answer_id}/mark", response_model=LookedAnswerResponse)
def mark_evaluation_answer(
    evaluation_id: UUID, answer_id: UUID, body: MarkBody, caller: AdminDep, services: ServicesDep
) -> LookedAnswerResponse:
    """Good or wrong. The same result in a later run needs nobody."""
    mark = Mark(body.good, None if body.good else body.step)
    return _looked(services.evaluation_reviews.mark(caller, EvaluationId(evaluation_id), AnswerId(answer_id), mark))


@router.get("/runs/{evaluation_id}", response_model=EvaluationDetailResponse)
def get_evaluation(evaluation_id: UUID, caller: AdminDep, services: ServicesDep) -> EvaluationDetailResponse:
    return _detail(*services.evaluation_runs.get(caller, EvaluationId(evaluation_id)))


@router.get("/runs/{evaluation_id}/rows", response_model=list[EvaluationRowResponse])
def list_evaluation_rows(
    evaluation_id: UUID,
    caller: AdminDep,
    services: ServicesDep,
    query: Annotated[EvaluationRowsQuery, Query()],
) -> list[EvaluationRowResponse]:
    """Questions `offset + 1` to `offset + limit`, each with the answer of every variant."""
    page = Page(query.offset, query.limit, query.failed_criteria)
    answers = services.evaluation_runs.answers(caller, EvaluationId(evaluation_id), page)
    rows: dict[int, EvaluationRowResponse] = {}
    for item in answers:
        row = rows.setdefault(
            item.position,
            EvaluationRowResponse(
                position=item.position,
                question=item.question,
                expected_answer=item.expected_answer,
                criterion=item.criterion,
                **_expectations(item.expectations),
                answers=[],
            ),
        )
        row.answers.append(_answer(item))
    return list(rows.values())


@router.post("/runs/{evaluation_id}/cancel", response_model=EvaluationResponse)
def cancel_evaluation(evaluation_id: UUID, caller: AdminDep, services: ServicesDep) -> EvaluationResponse:
    """Agents finish the answers they are making, workflow runs stop, and no new ones start."""
    return EvaluationResponse(**_evaluation(services.evaluation_runs.cancel(caller, EvaluationId(evaluation_id))))


@router.post("/runs/{evaluation_id}/resume", response_model=EvaluationResponse)
def resume_evaluation(evaluation_id: UUID, caller: AdminDep, services: ServicesDep) -> EvaluationResponse:
    """Answer what is missing or failed in an evaluation that ended; finished answers are kept."""
    return EvaluationResponse(**_evaluation(services.evaluation_runs.resume(caller, EvaluationId(evaluation_id))))


@router.delete("/runs/{evaluation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evaluation(evaluation_id: UUID, caller: AdminDep, services: ServicesDep) -> None:
    services.evaluation_runs.delete(caller, EvaluationId(evaluation_id))


@router.get("/runs/{evaluation_id}/result", response_class=Response)
def download_evaluation_result(evaluation_id: UUID, caller: AdminDep, services: ServicesDep) -> Response:
    return _workbook(services.evaluation_runs.export(caller, EvaluationId(evaluation_id)), "evaluation.xlsx")


def _expectations(wanted: Expectations) -> dict[str, Any]:
    return {
        "must_contain": list(wanted.must_contain),
        "expected_documents": list(wanted.documents),
        "expected_label": wanted.label,
    }


def _workbook(content: bytes, filename: str) -> Response:
    return Response(content, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/runs/{evaluation_id}/handoff", response_model=list[HandoffFileResponse])
def preview_handoff(
    evaluation_id: UUID, body: HandoffBody, caller: AdminDep, services: ServicesDep
) -> list[HandoffFileResponse]:
    """The files of a package for whoever builds the real product. Calls no model and stores nothing."""
    files = services.handoffs.package(caller, EvaluationId(evaluation_id), body.wanted())
    return [HandoffFileResponse(path=item.path, content=item.content) for item in files]


@router.post("/runs/{evaluation_id}/handoff/archive", response_class=Response)
def download_handoff(evaluation_id: UUID, body: HandoffBody, caller: AdminDep, services: ServicesDep) -> Response:
    """The same files as a ZIP archive."""
    files = services.handoffs.package(caller, EvaluationId(evaluation_id), body.wanted())
    headers = {"Content-Disposition": 'attachment; filename="handoff.zip"'}
    return Response(archive(files), media_type="application/zip", headers=headers)


def _board(board: Board) -> BoardResponse:
    variants = [
        VariantBoardResponse(
            approach=_approach(variant),
            good=found.good,
            wrong=found.wrong,
            review=found.review,
            steps=[StepCountResponse(**asdict(step)) for step in found.steps],
            signals=[
                SignalResponse(code=s.code, step=s.step, name=s.name, positions=list(s.positions))
                for s in found.signals
            ],
            since_last=SinceLastResponse(**asdict(found.since_last)) if found.since_last else None,
        )
        for variant, found in zip(board.evaluation.variants, board.variants, strict=True)
    ]
    return BoardResponse(variants=variants, answers=[_board_answer(answer) for answer in board.answers])


def _board_answer(answer: StoredAnswer) -> BoardAnswerResponse:
    outcome = answer.result.outcome
    return BoardAnswerResponse(
        id=answer.id,
        position=answer.position,
        question=answer.question[:SHOWN_QUESTION],
        variant=answer.variant,
        repeat=answer.repeat,
        status=answer.status,
        outcome=outcome.state if outcome else None,
        decided_by=outcome.by if outcome else None,
        step=outcome.step if outcome else None,
        parts=[
            BoardPartResponse(key=item.key, state=state)
            for item, state in zip(answer.result.parts, part_states(answer), strict=True)
        ],
    )


def _looked(looked: Looked) -> LookedAnswerResponse:
    answer, before = looked.answer, looked.good_before
    outcome = answer.result.outcome
    return LookedAnswerResponse(
        id=answer.id,
        position=answer.position,
        variant=answer.variant,
        repeat=answer.repeat,
        question=answer.question,
        inputs=dict(answer.inputs),
        expected_answer=answer.expected_answer,
        outcome=outcome.state if outcome else None,
        decided_by=outcome.by if outcome else None,
        step=outcome.step if outcome else None,
        reason=outcome.reason if outcome else "",
        parts=[
            AnswerPartResponse(
                key=item.key,
                name=item.name,
                kind=item.kind,
                value=item.value,
                state=state,
                problem=item.problem,
                good_before=before.get(item.key) if before.get(item.key) != item.value else None,
            )
            for item, state in zip(answer.result.parts, part_states(answer), strict=True)
        ],
        workflow_run_id=answer.workflow_run_id,
    )


def _question_set(record: QuestionSet) -> dict[str, Any]:
    generation = record.generation
    return {
        "id": record.id,
        "name": record.name,
        "questions": record.questions,
        "with_expected_answer": record.with_expected_answer,
        "with_criterion": record.with_criterion,
        "created_at": record.created_at,
        "status": record.status,
        "generation": generation
        and GenerationResponse(
            wanted=generation.wanted,
            made=generation.made,
            skipped=generation.skipped,
            requests=generation.usage.requests,
            input_tokens=generation.usage.input_tokens,
            output_tokens=generation.usage.output_tokens,
            error_code=generation.error_code,
        ),
    }


def _evaluation(record: Evaluation) -> dict[str, Any]:
    return {
        "id": record.id,
        "question_set_id": record.question_set_id,
        "question_set_name": record.question_set_name,
        "outcomes": [OutcomeCountsResponse(good=c.good, wrong=c.wrong, review=c.review) for c in record.outcomes],
        "approaches": [_approach(variant) for variant in record.variants],
        "metrics": list(record.metrics),
        "status": record.status,
        "error_code": record.error_code,
        "answers": record.counts.total,
        "done": record.counts.done,
        "failed": record.counts.failed,
        "created_at": record.created_at,
        "finished_at": record.finished_at,
    }


def _approach(variant: Variant) -> ApproachResponse:
    if isinstance(variant, KnowledgeVariant):
        return ApproachResponse(
            kind=variant.kind,
            id=None,
            name=variant.name,
            version=None,
            model=None,
            method=RetrievalMethod(variant.method),
            top_k=variant.top_k,
        )
    if isinstance(variant, WorkflowVariant):
        return ApproachResponse(
            kind=variant.kind, id=variant.workflow_id, name=variant.name, version=variant.version, model=None
        )
    model = EvaluationModelBody(provider=variant.model.provider, model=variant.model.model)
    return ApproachResponse(kind=variant.kind, id=variant.app_id, name=variant.name, version=None, model=model)


def _detail(record: Evaluation, summary: EvaluationSummary) -> EvaluationDetailResponse:
    return EvaluationDetailResponse(
        **_evaluation(record),
        criteria=list(record.criteria),
        variants=[
            VariantSummaryResponse(
                approach=_approach(variant),
                prompt=variant.prompt if isinstance(variant, AgentVariant) else None,
                means=[
                    MetricMeanResponse(metric=m.metric, mean=m.mean, scored=m.scored, spread=m.spread)
                    for m in found.means
                ],
                verdicts=[VerdictCountResponse.of(count) for count in found.verdicts],
                checks=[VerdictCountResponse.of(count) for count in found.checks],
                answered=found.answered,
                failed=found.failed,
                input_tokens=found.input_tokens,
                output_tokens=found.output_tokens,
                mean_latency_ms=found.mean_latency_ms,
            )
            for variant, found in zip(record.variants, summary.variants, strict=True)
        ],
        comparison=[
            MetricComparisonResponse(
                variant=c.variant,
                metric=c.metric,
                compared=c.compared,
                difference=c.difference,
                better=c.better,
                worse=c.worse,
                same=c.same,
                certainty=CertaintyResponse.of(c.certainty),
            )
            for c in summary.comparison
        ],
        criteria_comparison=[VerdictComparisonResponse.of(c) for c in summary.criteria_comparison],
        checks=[CheckBody.of(check) for check in record.checks],
        checks_comparison=[VerdictComparisonResponse.of(c) for c in summary.checks_comparison],
        repeats=record.repeats,
        failed_criteria=summary.failed_criteria,
        judge=EvaluationModelBody.of(record.judge),
        embedding=EvaluationModelBody.of(record.embedding),
        use_tools=record.use_tools,
        judge_requests=record.judge_usage.requests,
        judge_input_tokens=record.judge_usage.input_tokens,
        judge_output_tokens=record.judge_usage.output_tokens,
    )


def _answer(item: StoredAnswer) -> EvaluationAnswerResponse:
    result = item.result
    return EvaluationAnswerResponse(
        variant=item.variant,
        repeat=item.repeat,
        status=item.status,
        answer=result.answer,
        contexts=list(result.contexts),
        documents=list(result.documents),
        checks=[CheckResultResponse(check=c.check, passed=c.passed, detail=c.detail) for c in result.checks],
        tools=list(result.tools),
        scores=dict(result.scores or {}),
        problems=[MetricProblemResponse(metric=p.metric, problem=p.problem) for p in result.problems],
        verdicts=[
            VerdictResponse(criterion=v.criterion, passed=v.passed, reason=v.reason, problem=v.problem)
            for v in result.verdicts
        ],
        error_code=result.error_code,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=result.latency_ms,
        workflow_run_id=item.workflow_run_id,
    )
