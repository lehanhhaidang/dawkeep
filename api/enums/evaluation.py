"""Enums of the evaluation slice. Metric names are canonical: no scoring library's own names leak out."""

from enum import StrEnum


class MetricName(StrEnum):
    FAITHFULNESS = "faithfulness"
    ANSWER_RELEVANCY = "answer_relevancy"
    ANSWER_CORRECTNESS = "answer_correctness"
    SEMANTIC_SIMILARITY = "semantic_similarity"
    CONTEXT_PRECISION = "context_precision"
    CONTEXT_RECALL = "context_recall"
    CONTEXT_RELEVANCE = "context_relevance"


class MetricGroup(StrEnum):
    ANSWER = "answer"
    RETRIEVAL = "retrieval"


class ScoreProblem(StrEnum):
    """Why one metric of one row has no value. The row's other metrics are unaffected."""

    MISSING_CONTEXTS = "missing_contexts"
    MISSING_EXPECTED_ANSWER = "missing_expected_answer"
    JUDGE_FAILED = "judge_failed"
    EMBEDDING_FAILED = "embedding_failed"
    NO_ANSWER = "no_answer"
    """The variant only searches, so there is no answer to score."""
    NO_SCORE = "no_score"
    """The library returned no finite score, for example when no statements were found."""


class EvaluationStatus(StrEnum):
    """pending → running → completed | failed | cancelled. A run that ended can be continued, which sets it back to
    pending."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_EVALUATIONS = (EvaluationStatus.PENDING, EvaluationStatus.RUNNING)


class CheckKind(StrEnum):
    """Rules that pass or fail an answer without a judge (specs EV-02 and EV-03)."""

    MUST_CONTAIN = "must_contain"
    """Every text of the question's own list."""
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    EQUALS_EXPECTED = "equals_expected"
    JSON = "json"
    MAX_SECONDS = "max_seconds"
    MAX_TOKENS = "max_tokens"
    FOUND_DOCUMENTS = "found_documents"
    """Every document the question expects is among the passages found."""
    STEP_GIVES = "step_gives"
    """A step of a workflow gives the question's expected label."""


class Compared(StrEnum):
    """What a comparison of two variants is about."""

    METRIC = "metric"
    CRITERION = "criterion"
    CHECK = "check"


class VariantKind(StrEnum):
    AGENT = "agent"
    WORKFLOW = "workflow"
    KNOWLEDGE = "knowledge"
    """Only searches; it writes no answer."""


class AnswerStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    """A worker answers it now, with an agent."""
    ASKED = "asked"
    """A workflow run answers it; no worker waits (spec EV-01)."""
    DONE = "done"
    FAILED = "failed"


class QuestionSetStatus(StrEnum):
    """Generated sets: generating → review → ready, or generating → failed without any question (spec P7-05a)."""

    READY = "ready"
    GENERATING = "generating"
    REVIEW = "review"
    """An admin has to look at the generated questions before an evaluation may use them."""
    FAILED = "failed"


class QuestionKind(StrEnum):
    DIRECT = "direct"
    """Asks for one fact of the passage."""
    SITUATIONAL = "situational"
    """The person describes their situation, then asks."""
    TWO_PART = "two_part"
    """Two things in one question."""
    OUT_OF_SCOPE = "out_of_scope"
    """Close to the topic, but the documents do not answer it."""


class QuestionFileProblem(StrEnum):
    """Why an uploaded file is not a list of questions."""

    UNSUPPORTED_TYPE = "unsupported_type"
    TOO_LARGE = "too_large"
    UNREADABLE = "unreadable"
    NOT_UTF8 = "not_utf8"
    NO_QUESTION_COLUMN = "no_question_column"
    ROW_WITHOUT_QUESTION = "row_without_question"
    ROW_TOO_LONG = "row_too_long"
    TOO_MANY_QUESTIONS = "too_many_questions"
    NO_QUESTIONS = "no_questions"


class PartProblem(StrEnum):
    """What is plainly wrong with the result of a step (spec EV-06)."""

    FAILED = "failed"
    EMPTY = "empty"
    NOTHING_FOUND = "nothing_found"
    TOOLS_LEFT_OUT = "tools_left_out"
    TOOL_REFUSED = "tool_refused"


class OutcomeState(StrEnum):
    GOOD = "good"
    WRONG = "wrong"
    REVIEW = "review"
    """A person has to look."""


class OutcomeBy(StrEnum):
    """Who or what decided."""

    PERSON = "person"
    KNOWN = "known"
    """The same result was marked before."""
    MEANING = "meaning"
    """A judge says it means the same as one marked good."""
    RULES = "rules"
    ERROR = "error"


class PartState(StrEnum):
    GOOD = "good"
    WRONG = "wrong"
    AFTER = "after"
    """Behind the step that went wrong, so it cannot be blamed."""
    UNSURE = "unsure"


class SignalCode(StrEnum):
    """What looks strange without anybody marking."""

    FAILED = "failed"
    EMPTY = "empty"
    NOTHING_FOUND = "nothing_found"
    TOOLS_LEFT_OUT = "tools_left_out"
    TOOL_REFUSED = "tool_refused"
    ALWAYS_THE_SAME = "always_the_same"
    CHANGES_EACH_TIME = "changes_each_time"


class WarningCode(StrEnum):
    """What is probably wrong with a setup before it starts."""

    SEARCH_TOOL_MISSING = "search_tool_missing"
    TOOL_NEEDS_APPROVAL = "tool_needs_approval"
    KNOWLEDGE_EMPTY = "knowledge_empty"
    COLUMN_UNUSED = "column_unused"
    DIFFERENT_MODELS = "different_models"
    DIFFERENT_PASSAGES = "different_passages"
