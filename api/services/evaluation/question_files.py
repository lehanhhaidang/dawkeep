"""Read a list of questions from a spreadsheet or a CSV file (spec P7-02, item 1)."""

import csv
import io
from collections.abc import Iterable, Iterator, Mapping, Sequence
from itertools import chain
from operator import itemgetter
from typing import Any, Protocol

from enums.evaluation import QuestionFileProblem
from services.chat.service import MAX_QUESTION_LENGTH
from services.evaluation.run_contracts import (
    MAX_CRITERION_LENGTH,
    MAX_EXPECTATIONS,
    MAX_INPUT_LENGTH,
    MAX_INPUTS,
    Expectations,
    InvalidEvaluationError,
    InvalidQuestionFileError,
    Question,
)
from services.files.checks import check_unpacked_size, content_matches, extension_of
from services.files.contracts import FileUnpacksTooLargeError
from services.workflows.run_contracts import NodeFailedError

QUESTION, EXPECTED_ANSWER, CRITERIA = "question", "expected_answer", "criteria"
MUST_CONTAIN, DOCUMENTS, LABEL = "must_contain", "expected_documents", "expected_label"
HEADERS = (QUESTION, EXPECTED_ANSWER, CRITERIA, MUST_CONTAIN, DOCUMENTS, LABEL)
SEPARATOR = ";"
"""Between the texts of one cell."""
EXAMPLES = (
    ("What are your opening hours?", "Monday to Friday, 9:00 to 17:00.", "", "9:00; 17:00", "Handbook", ""),
    ("Who can approve a refund?", "", "Says whom to contact, without promising a refund.", "", "", "refund"),
)
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ANSWER_LENGTH = 20_000
LENGTH_LIMITS = (
    f"A question may have {MAX_QUESTION_LENGTH} characters, an expected answer {MAX_ANSWER_LENGTH}, "
    f"and a criterion {MAX_CRITERION_LENGTH}. What it must contain, and its documents, may be {MAX_EXPECTATIONS} texts "
    f"of {MAX_CRITERION_LENGTH}, and a label {MAX_CRITERION_LENGTH}. A case may have {MAX_INPUTS} inputs of "
    f"{MAX_INPUT_LENGTH} characters."
)


class Workbooks(Protocol):
    """Spreadsheet values only; formulas are never evaluated."""

    def read(self, raw: bytes) -> Iterator[tuple[str, list[Any]]]: ...

    def write(self, rows: list[list[Any]]) -> bytes: ...


def template(workbooks: Workbooks) -> bytes:
    return workbooks.write([list(HEADERS), *(list(row) for row in EXAMPLES)])


def template_for(workbooks: Workbooks, fields: Sequence[str], *, takes_chat: bool) -> bytes:
    """Columns for the Start fields of a workflow."""
    return workbooks.write([[*((QUESTION,) if takes_chat else ()), *fields, EXPECTED_ANSWER]])


def asked_as(inputs: Mapping[str, str]) -> str:
    """The question of a case that only has inputs: for lists, for the judge, and for an agent."""
    return "\n".join(f"{name}: {text}" for name, text in inputs.items())[:MAX_QUESTION_LENGTH]


def checked_question(written: Question) -> Question:
    """A question typed by hand, held to the limits of an uploaded one. Raises `InvalidEvaluationError`."""
    wanted = written.expectations
    clean = _question(
        written.question,
        written.expected_answer,
        written.criterion,
        Expectations(_texts(wanted.must_contain), _texts(wanted.documents), _text(wanted.label) or None),
        {name.strip(): text for name, value in written.inputs.items() if (text := _text(value)) and name.strip()},
    )
    if not clean.question:
        raise InvalidEvaluationError("Write a question, or fill in an input.")
    if _too_long(clean):
        raise InvalidEvaluationError(f"The text is too long. {LENGTH_LIMITS}")
    return clean


def read_questions(
    filename: str, data: bytes, workbooks: Workbooks, max_rows: int
) -> tuple[list[Question], tuple[str, ...]]:
    """The questions of the first sheet, and the names of the columns that are inputs of a workflow.

    Raises `InvalidQuestionFileError` with what to change.
    """
    rows = _rows(filename, data, workbooks)
    header = [_text(cell) for cell in next(rows, [])]
    columns = {name.lower().replace(" ", "_"): index for index, name in reversed(list(enumerate(header))) if name}
    inputs = {name: index for index, name in reversed(list(enumerate(header))) if _is_input(name)}
    inputs = dict(sorted(inputs.items(), key=itemgetter(1)))
    if QUESTION not in columns and not inputs:
        found = ", ".join(name for name in header if name) or "none"
        raise InvalidQuestionFileError(
            QuestionFileProblem.NO_QUESTION_COLUMN,
            f"The first row must name a column `{QUESTION}`. Columns found: {found}.",
        )
    questions: list[Question] = []
    for number, row in enumerate(rows, start=2):
        cells = {name: _cell(row, columns.get(name)) for name in HEADERS}
        question = _question(
            cells[QUESTION],
            cells[EXPECTED_ANSWER],
            cells[CRITERIA],
            Expectations(
                _texts(cells[MUST_CONTAIN].split(SEPARATOR)),
                _texts(cells[DOCUMENTS].split(SEPARATOR)),
                cells[LABEL] or None,
            ),
            {name: text for name, index in inputs.items() if (text := _cell(row, index))},
        )
        if not question.question:
            if any(_text(cell) for cell in row):
                raise InvalidQuestionFileError(
                    QuestionFileProblem.ROW_WITHOUT_QUESTION, f"Row {number} has no question.", number
                )
            continue
        if _too_long(question):
            raise InvalidQuestionFileError(
                QuestionFileProblem.ROW_TOO_LONG,
                f"Row {number} is too long. {LENGTH_LIMITS}",
                number,
            )
        if len(questions) == max_rows:
            raise InvalidQuestionFileError(
                QuestionFileProblem.TOO_MANY_QUESTIONS,
                f"The file has more than {max_rows} questions. Split it into smaller sets.",
            )
        questions.append(question)
    if not questions:
        raise InvalidQuestionFileError(QuestionFileProblem.NO_QUESTIONS, "The file has no questions.")
    return questions, tuple(inputs)


def _is_input(name: str) -> bool:
    return bool(name) and name.lower().replace(" ", "_") not in HEADERS


def _rows(filename: str, data: bytes, workbooks: Workbooks) -> Iterator[Sequence[Any]]:
    extension = extension_of(filename)
    if extension not in {"xlsx", "csv"}:
        raise InvalidQuestionFileError(QuestionFileProblem.UNSUPPORTED_TYPE, "Upload an .xlsx or .csv file.")
    if len(data) > MAX_FILE_BYTES:
        raise InvalidQuestionFileError(
            QuestionFileProblem.TOO_LARGE, f"The file is larger than {MAX_FILE_BYTES // 1024 // 1024} MB."
        )
    if not content_matches(extension, data):
        raise _unreadable()
    try:
        check_unpacked_size(extension, data)
    except FileUnpacksTooLargeError as error:
        raise InvalidQuestionFileError(QuestionFileProblem.TOO_LARGE, error.message) from error
    return _csv_rows(data) if extension == "csv" else _first_sheet(workbooks.read(data))


def _first_sheet(cells: Iterable[tuple[str, list[Any]]]) -> Iterator[Sequence[Any]]:
    first: str | None = None
    try:
        for sheet, row in cells:
            if first is None:
                first = sheet
            if sheet != first:
                return
            yield row
    except NodeFailedError as error:
        raise _unreadable() from error


def _csv_rows(data: bytes) -> Iterator[Sequence[Any]]:
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError as error:
        raise InvalidQuestionFileError(
            QuestionFileProblem.NOT_UTF8, "Save the CSV file with UTF-8 encoding."
        ) from error
    lines = io.StringIO(text, newline="")
    header = lines.readline()
    delimiter = max(",;\t", key=header.count)
    try:
        yield from csv.reader(chain([header], lines), delimiter=delimiter)
    except csv.Error as error:
        raise _unreadable() from error


def _unreadable() -> InvalidQuestionFileError:
    return InvalidQuestionFileError(QuestionFileProblem.UNREADABLE, "The file is damaged or is not what its name says.")


def _question(
    question: Any, expected_answer: Any, criterion: Any, expectations: Expectations, inputs: Mapping[str, str]
) -> Question:
    text = _text(question) or asked_as(inputs)
    return Question(text, _text(expected_answer) or None, _text(criterion) or None, expectations, inputs)


def _texts(values: Iterable[Any]) -> tuple[str, ...]:
    """Without empty and repeated ones."""
    return tuple(dict.fromkeys(text for value in values if (text := _text(value))))


def _too_long(question: Question) -> bool:
    wanted = question.expectations
    lists = (wanted.must_contain, wanted.documents)
    if any(len(texts) > MAX_EXPECTATIONS for texts in lists):
        return True
    if any(len(text) > MAX_CRITERION_LENGTH for text in (*wanted.must_contain, *wanted.documents, wanted.label or "")):
        return True
    if len(question.inputs) > MAX_INPUTS or any(len(text) > MAX_INPUT_LENGTH for text in question.inputs.values()):
        return True
    return (
        len(question.question) > MAX_QUESTION_LENGTH
        or len(question.expected_answer or "") > MAX_ANSWER_LENGTH
        or len(question.criterion or "") > MAX_CRITERION_LENGTH
    )


def _cell(row: Sequence[Any], index: int | None) -> str:
    return _text(row[index]) if index is not None and index < len(row) else ""


def _text(value: Any) -> str:
    # A NUL character cannot be stored.
    return "" if value is None else str(value).replace("\x00", "").strip()
