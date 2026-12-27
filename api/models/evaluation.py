"""Question sets and evaluations of agents (spec P7-02)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from enums.evaluation import AnswerStatus, EvaluationStatus, OutcomeBy, OutcomeState, QuestionSetStatus
from models.base import IdMixin, TimestampMixin, TypeBase
from models.column_lengths import CODE_LENGTH, MODEL_LENGTH, NAME_LENGTH
from models.types import EnumText, JSONColumn, LongText, StringUUID


class EvaluationDataset(IdMixin, TimestampMixin, TypeBase):
    """A named list of questions, called a question set in the Admin UI."""

    __tablename__ = "evaluation_datasets"
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)

    workspace_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("workspaces.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    status: Mapped[QuestionSetStatus] = mapped_column(
        EnumText(QuestionSetStatus), default=QuestionSetStatus.READY, server_default="ready"
    )
    generation: Mapped[dict[str, Any] | None] = mapped_column(JSONColumn, default=None)
    """How its questions are generated from documents, and how far that is (spec P7-05a); None for other sets."""


class EvaluationDatasetRow(IdMixin, TimestampMixin, TypeBase):
    """`position` starts at 1."""

    __tablename__ = "evaluation_dataset_rows"
    __table_args__ = (UniqueConstraint("dataset_id", "position"),)

    workspace_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("workspaces.id", ondelete="CASCADE"))
    dataset_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("evaluation_datasets.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(LongText)
    expected_answer: Mapped[str | None] = mapped_column(LongText, default=None)
    criterion: Mapped[str | None] = mapped_column(LongText, default=None)
    """What the answer to this question has to meet (spec P7-10)."""
    expectations: Mapped[dict[str, Any]] = mapped_column(JSONColumn, default_factory=dict, server_default=text("'{}'"))
    """`{must_contain, documents, label}`, for checks without a judge; what is empty is left out."""
    inputs: Mapped[dict[str, str]] = mapped_column(JSONColumn, default_factory=dict, server_default=text("'{}'"))
    """Values for the Start fields of a workflow, by name (spec EV-06)."""
    source: Mapped[dict[str, Any] | None] = mapped_column(JSONColumn, default=None)
    """The kind and the passage a generated question comes from; None for others. The passage is a copy."""


class EvaluationRun(IdMixin, TimestampMixin, TypeBase):
    """One evaluation. It keeps copies of what it started with, so it stays readable after the question set, an agent,
    or a workflow changed or was deleted."""

    __tablename__ = "evaluation_runs"
    __table_args__ = (Index("ix_evaluation_runs_workspace_created", "workspace_id", "created_at"),)

    workspace_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("workspaces.id", ondelete="CASCADE"))
    dataset_id: Mapped[UUID | None] = mapped_column(
        StringUUID, ForeignKey("evaluation_datasets.id", ondelete="SET NULL")
    )
    dataset_name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    variants: Mapped[list[dict[str, Any]]] = mapped_column(JSONColumn)
    """`{kind: agent, app_id, name, prompt, provider, model}`, `{kind: workflow, workflow_id, name, version,
    question_field}`, or `{kind: knowledge, knowledge_base_ids, name, method, top_k, score_threshold}`. The
    ids may be those of something deleted since."""
    metrics: Mapped[list[str]] = mapped_column(JSONColumn)
    judge_provider: Mapped[str | None] = mapped_column(String(CODE_LENGTH))
    judge_model: Mapped[str | None] = mapped_column(String(MODEL_LENGTH))
    embedding_provider: Mapped[str | None] = mapped_column(String(CODE_LENGTH))
    embedding_model: Mapped[str | None] = mapped_column(String(MODEL_LENGTH))
    use_tools: Mapped[bool] = mapped_column(Boolean)
    criteria: Mapped[list[str]] = mapped_column(JSONColumn, default_factory=list, server_default=text("'[]'"))
    """Checked on every answer; an answer's verdicts point here by index."""
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JSONColumn, default_factory=list, server_default=text("'[]'"))
    """`{kind, text, number, schema, step, path}`; an answer's check results point here by index."""
    repeats: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    same_meaning: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    """The judge compares an answer that needs a look with one marked good before."""
    certainty: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONColumn, default_factory=list, server_default=text("'[]'")
    )
    """`{variant, of, key, clear, low, high}`, written when every answer was made."""
    snapshots: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONColumn, default_factory=list, server_default=text("'[]'"), deferred=True
    )
    """Per variant: the graph of a workflow, and what it reads (spec EV-01, 3.6). Large, so it is only loaded on
    purpose. Empty for evaluations from before it was kept."""
    status: Mapped[EvaluationStatus] = mapped_column(EnumText(EvaluationStatus), default=EvaluationStatus.PENDING)
    error_code: Mapped[str | None] = mapped_column(String(CODE_LENGTH), default=None)
    judge_requests: Mapped[int] = mapped_column(Integer, default=0)
    judge_input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    judge_output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class EvaluationAnswer(IdMixin, TimestampMixin, TypeBase):
    """The answer of one variant to one question, with its scores."""

    __tablename__ = "evaluation_answers"
    __table_args__ = (UniqueConstraint("run_id", "position", "variant", "repeat"),)

    workspace_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("workspaces.id", ondelete="CASCADE"))
    run_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("evaluation_runs.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    variant: Mapped[int] = mapped_column(Integer)
    """Index into the evaluation's `variants`."""
    repeat: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"), kw_only=True)
    """Which time the question is asked, from 1."""
    question: Mapped[str] = mapped_column(LongText)
    expected_answer: Mapped[str | None] = mapped_column(LongText)
    criterion: Mapped[str | None] = mapped_column(LongText, default=None)
    """The question's own, copied when the evaluation started."""
    expectations: Mapped[dict[str, Any]] = mapped_column(JSONColumn, default_factory=dict, server_default=text("'{}'"))
    """The question's own, copied like its criterion."""
    status: Mapped[AnswerStatus] = mapped_column(EnumText(AnswerStatus), default=AnswerStatus.PENDING)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    """Workers that took it since it was last pending on purpose."""
    answer: Mapped[str] = mapped_column(LongText, default="")
    contexts: Mapped[list[str]] = mapped_column(JSONColumn, default_factory=list)
    documents: Mapped[list[str]] = mapped_column(JSONColumn, default_factory=list, server_default=text("'[]'"))
    """The document of each passage; empty for answers from before it was kept."""
    tools: Mapped[list[str]] = mapped_column(JSONColumn, default_factory=list)
    scores: Mapped[dict[str, float]] = mapped_column(JSONColumn, default_factory=dict)
    problems: Mapped[list[dict[str, Any]]] = mapped_column(JSONColumn, default_factory=list)
    verdicts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONColumn, default_factory=list, server_default=text("'[]'")
    )
    """`{criterion, passed, reason, problem}`; `criterion` is None for the question's own."""
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JSONColumn, default_factory=list, server_default=text("'[]'"))
    """`{check, passed, detail}`; one that does not apply to this answer is left out."""
    error_code: Mapped[str | None] = mapped_column(String(CODE_LENGTH), default=None)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    workflow_run_id: Mapped[UUID | None] = mapped_column(StringUUID, default=None)
    """The run that answers it. No foreign key: the id is chosen before the run exists, and runs are forgotten after
    a while."""
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    question_id: Mapped[UUID | None] = mapped_column(StringUUID, default=None)
    """The case in its set, to find it again in another run. No foreign key: the answer outlives it."""
    inputs: Mapped[dict[str, str]] = mapped_column(JSONColumn, default_factory=dict, server_default=text("'{}'"))
    """The case's own, copied like its question."""
    facts: Mapped[list[dict[str, Any]]] = mapped_column(JSONColumn, default_factory=list, server_default=text("'[]'"))
    """`{key, name, kind, digest, problem, known, free}` of each step's result, in order (spec EV-06, 3.2)."""
    parts: Mapped[dict[str, str]] = mapped_column(JSONColumn, default_factory=dict, server_default=text("'{}'"))
    """The result itself, by step. Apart from the facts, because it is long."""
    outcome: Mapped[OutcomeState | None] = mapped_column(EnumText(OutcomeState), default=None)
    outcome_by: Mapped[OutcomeBy | None] = mapped_column(EnumText(OutcomeBy), default=None)
    outcome_step: Mapped[str | None] = mapped_column(String(CODE_LENGTH), default=None)
    outcome_reason: Mapped[str] = mapped_column(LongText, default="", server_default=text("''"))


class EvaluationKnownResult(IdMixin, TimestampMixin, TypeBase):
    """What a person said about one result of one step for one case. The same result later needs nobody."""

    __tablename__ = "evaluation_known_results"
    __table_args__ = (UniqueConstraint("approach_id", "question_id", "step", "digest"),)

    workspace_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("workspaces.id", ondelete="CASCADE"))
    approach_id: Mapped[UUID] = mapped_column(StringUUID)
    """An agent, a workflow, or an id made from the knowledge bases of a search. No foreign key for that reason."""
    question_id: Mapped[UUID] = mapped_column(StringUUID, ForeignKey("evaluation_dataset_rows.id", ondelete="CASCADE"))
    step: Mapped[str] = mapped_column(String(CODE_LENGTH))
    digest: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(LongText)
    good: Mapped[bool] = mapped_column(Boolean)
