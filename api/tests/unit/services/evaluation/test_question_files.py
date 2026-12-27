"""Reading a list of questions from a file (spec P7-02, item 1)."""

import pytest

from adapters.workflows.spreadsheets import Spreadsheets
from enums.evaluation import QuestionFileProblem
from services.evaluation.question_files import read_questions, template
from services.evaluation.run_contracts import Expectations, InvalidQuestionFileError, Question
from services.files import checks

BOOKS = Spreadsheets()


def read(data: bytes, name: str = "q.csv", max_rows: int = 10) -> tuple[list[Question], tuple[str, ...]]:
    return read_questions(name, data, BOOKS, max_rows)


def test_the_template_can_be_uploaded_back() -> None:
    questions, ignored = read(template(BOOKS), "questions.xlsx")

    assert [q.expected_answer is None for q in questions] == [False, True]
    assert [q.criterion is None for q in questions] == [True, False]
    assert ignored == ()


def test_columns_are_found_by_name_and_others_are_inputs() -> None:
    data = "\ufeffTopic;Expected Answer;Question\nHR;12 ngày;Nghỉ phép mấy ngày?\n;;\nHR;;Ai duyệt?\n".encode()

    questions, inputs = read(data)

    assert questions == [
        Question("Nghỉ phép mấy ngày?", "12 ngày", inputs={"Topic": "HR"}),
        Question("Ai duyệt?", inputs={"Topic": "HR"}),
    ]
    assert inputs == ("Topic",)


def test_a_case_may_have_inputs_and_no_question() -> None:
    questions, inputs = read(b"cv,years,expected_answer\nAn,3,fits\nBinh,,\n")

    assert questions == [
        Question("cv: An\nyears: 3", "fits", inputs={"cv": "An", "years": "3"}),
        Question("cv: Binh", inputs={"cv": "Binh"}),
    ]
    assert inputs == ("cv", "years")


def test_a_question_may_have_a_criterion() -> None:
    questions, inputs = read(b"question,Criteria\nOne?, Mentions project X. \nTwo?,\n")

    assert questions == [Question("One?", criterion="Mentions project X."), Question("Two?")]
    assert inputs == ()


def test_a_quoted_cell_may_span_lines() -> None:
    assert read(b'question,expected_answer\n"One\ntwo?","a, b"\n')[0] == [Question("One\ntwo?", "a, b")]


def test_a_number_in_a_spreadsheet_is_text() -> None:
    data = BOOKS.write([["question", "expected_answer"], ["2 + 2?", 4]])

    assert read(data, "q.xlsx")[0] == [Question("2 + 2?", "4")]


@pytest.mark.parametrize(
    ("data", "name", "words"),
    [
        (b"expected_answer,criteria\nHi,Hello\n", "q.csv", "`question`"),
        (b"question\n", "q.csv", "no questions"),
        (b"question,expected_answer\n,only an answer\n", "q.csv", "Row 2"),
        (b"question\n1\n2\n3\n4\n", "q.csv", "more than 3"),
        (b"question\n" + b"x" * 8001 + b"\n", "q.csv", "Row 2 is too long"),
        (b"question,criteria\nHi," + b"x" * 501 + b"\n", "q.csv", "Row 2 is too long"),
        ("question\ncâu hỏi\n".encode("cp1258", "replace") + b"\xff", "q.csv", "UTF-8"),
        (b"question\nHi\n", "q.txt", ".xlsx or .csv"),
        (b"not a workbook", "q.xlsx", "damaged"),
    ],
)
def test_a_file_that_cannot_be_used_says_why(data: bytes, name: str, words: str) -> None:
    with pytest.raises(InvalidQuestionFileError) as raised:
        read(data, name, max_rows=3)
    assert words in raised.value.message


def test_a_workbook_that_unpacks_to_too_much_is_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "MAX_TEXT_BYTES", {"xlsx": 100})

    with pytest.raises(InvalidQuestionFileError) as raised:
        read(BOOKS.write([["question"], ["Hi"]]), "q.xlsx")

    assert raised.value.reason is QuestionFileProblem.TOO_LARGE


def test_a_question_may_say_what_checks_look_for() -> None:
    data = (
        "question,Must contain,expected_documents,expected_label\nPhạt bao nhiêu?,Điều 301; 8%;;8%,Luật,luat\nHi,,,\n"
    )

    questions, ignored = read(data.encode())

    wanted = Expectations(("Điều 301", "8%"), ("Luật",), "luat")
    assert questions == [Question("Phạt bao nhiêu?", expectations=wanted), Question("Hi")]
    assert ignored == ()


def test_too_many_texts_to_look_for_are_refused() -> None:
    texts = ";".join(str(n) for n in range(21))
    with pytest.raises(InvalidQuestionFileError):
        read(f"question,must_contain\nHi,{texts}\n".encode())
