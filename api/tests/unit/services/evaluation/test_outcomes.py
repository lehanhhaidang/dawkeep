"""Marks, outcomes, and the board (spec EV-06, 3.2 to 3.6)."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from enums.evaluation import (
    AnswerStatus,
    CheckKind,
    OutcomeBy,
    OutcomeState,
    PartProblem,
    PartState,
    SignalCode,
)
from services.evaluation.board import part_states, variant_board
from services.evaluation.contracts import Verdict
from services.evaluation.outcomes import Mark, decide, learned, marked, with_known
from services.evaluation.parts import ANSWER, Part, part, step_value
from services.evaluation.run_contracts import (
    AnswerId,
    AnswerResult,
    Check,
    CheckResult,
    EvaluationId,
    Outcome,
    StoredAnswer,
)

GOOD, WRONG, REVIEW = OutcomeState.GOOD, OutcomeState.WRONG, OutcomeState.REVIEW


def parts(read: Any = "7 years", score: Any = 80, answer: Any = "Fits") -> tuple[Part, ...]:
    return (
        part("read", "Read the CV", "llm", read),
        part("score", "Score", "llm", score),
        part(ANSWER, "", "answer", answer),
    )


def told(result: AnswerResult, mark: Mark, *checks: Check) -> Outcome:
    """What the same or a changed result becomes after `mark` on `parts()`."""
    known = learned(parts(), mark)
    return decide(replace(result, parts=with_known(result.parts, known)), checks)


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("Fits  well\n", "Fits well", True),
        ("Đạt", "\u0110a\u0323t", True),
        ({"a": 1, "b": 2}, {"b": 2, "a": 1}, True),
        ({"years": 7}, {"years": 8}, False),
        ("Fits", "fits", False),
        (7, "7", True),
    ],
)
def test_results_are_the_same_whatever_their_layout(one: Any, other: Any, same: bool) -> None:
    assert (part("a", "", "llm", one).digest == part("a", "", "llm", other).digest) is same


@pytest.mark.parametrize(
    ("outputs", "value"),
    [
        ({"text": "Hi"}, "Hi"),
        ({"text": '{"a": 1}', "structured": {"a": 1}}, {"a": 1}),
        (
            {"passages": [{"document": "Law", "text": "8%", "score": 0.3}], "text": "8%"},
            [{"document": "Law", "text": "8%"}],
        ),
        ({"answer": "Hi", "sources": [], "chat_run_id": "x"}, "Hi"),
        ({"items": [1], "count": 1}, {"items": [1], "count": 1}),
    ],
)
def test_a_step_gives_its_result_without_what_changes_every_time(outputs: dict[str, Any], value: Any) -> None:
    assert step_value(outputs) == value


def test_an_answer_nobody_saw_needs_a_look() -> None:
    assert decide(AnswerResult(parts=parts()), ()) == Outcome(REVIEW)


def test_a_marked_answer_is_never_asked_about_again() -> None:
    assert told(AnswerResult(parts=parts()), Mark(good=True)) == Outcome(GOOD, OutcomeBy.KNOWN)
    # Another way to the same answer is fine.
    assert told(AnswerResult(parts=parts(read="seven")), Mark(good=True)).state is GOOD
    assert told(AnswerResult(parts=parts(answer="Does not fit")), Mark(good=True)) == Outcome(REVIEW)


def test_a_wrong_step_is_recognized_and_named() -> None:
    mark = Mark(good=False, step="score")
    assert marked(mark) == Outcome(WRONG, OutcomeBy.PERSON, "score")
    known = learned(parts(), mark)
    assert [good for (key, _), good in known.items()] == [True, False]
    assert {key for key, _ in known} == {"read", "score"}
    assert told(AnswerResult(parts=parts()), mark) == Outcome(WRONG, OutcomeBy.KNOWN, "score")
    assert told(AnswerResult(parts=parts(score=60)), mark).state is REVIEW


def test_not_sure_where_remembers_only_the_answer() -> None:
    assert {key for key, _ in learned(parts(), Mark(good=False))} == {ANSWER}


def test_a_failed_step_is_not_remembered_as_good() -> None:
    given = (part("read", "", "llm", "x", PartProblem.FAILED), part(ANSWER, "", "answer", "Sorry"))
    assert {key for key, _ in learned(given, Mark(good=True))} == {ANSWER}


def test_errors_come_first_except_those_of_the_judge() -> None:
    failed = AnswerResult(parts=(part("score", "", "llm", "boom", PartProblem.FAILED),), error_code="no_model")
    assert decide(failed, ()) == Outcome(WRONG, OutcomeBy.ERROR, "score", "no_model")
    assert decide(AnswerResult(error_code="agent_deleted"), ()).step == ANSWER
    assert decide(AnswerResult(parts=parts(), error_code="scoring_failed"), ()) == Outcome(REVIEW)


LABEL = Check(CheckKind.STEP_GIVES, step="read", path="text")
DOCUMENTS, FAST = Check(CheckKind.FOUND_DOCUMENTS), Check(CheckKind.MAX_SECONDS, number=5)


@pytest.mark.parametrize(
    ("checks", "results", "verdicts", "outcome"),
    [
        ((LABEL,), (CheckResult(0, False, "law"),), (), Outcome(WRONG, OutcomeBy.RULES, "read", "law")),
        ((DOCUMENTS,), (CheckResult(0, False, "Contract"),), (), Outcome(WRONG, OutcomeBy.RULES, ANSWER, "Contract")),
        ((LABEL,), (CheckResult(0, True),), (), Outcome(GOOD, OutcomeBy.RULES)),
        ((FAST,), (CheckResult(0, True),), (), Outcome(REVIEW)),
        ((FAST,), (CheckResult(0, False, "9.0"),), (), Outcome(WRONG, OutcomeBy.RULES, ANSWER, "9.0")),
        ((), (), (Verdict(None, True, "Fine"),), Outcome(GOOD, OutcomeBy.RULES)),
        ((), (), (Verdict(0, True, ""), Verdict(1, False, "Rude")), Outcome(WRONG, OutcomeBy.RULES, ANSWER, "Rude")),
        ((), (), (Verdict(0, None, ""),), Outcome(REVIEW)),
    ],
)
def test_rules_decide_when_nobody_marked(checks: Any, results: Any, verdicts: Any, outcome: Outcome) -> None:
    assert decide(AnswerResult(parts=parts(), checks=results, verdicts=verdicts), checks) == outcome


def test_a_person_wins_over_the_rules() -> None:
    refused = AnswerResult(parts=parts(), checks=(CheckResult(0, False, "law"),))
    assert told(refused, Mark(good=True), LABEL) == Outcome(GOOD, OutcomeBy.KNOWN)


CASES = [uuid4() for _ in range(6)]


def answer(
    position: int, outcome: Outcome | None, given: tuple[Part, ...] = (), *, repeat: int = 1, case: UUID | None = None
) -> StoredAnswer:
    return StoredAnswer(
        id=AnswerId(uuid4()),
        position=position,
        variant=0,
        question=f"Case {position}",
        expected_answer=None,
        status=AnswerStatus.DONE,
        result=AnswerResult(parts=given or parts(read=position, score=position, answer=str(position)), outcome=outcome),
        repeat=repeat,
        question_id=case or CASES[position],
    )


def test_the_board_says_where_it_breaks() -> None:
    board = variant_board(
        [
            answer(1, Outcome(GOOD, OutcomeBy.PERSON)),
            answer(2, Outcome(WRONG, OutcomeBy.PERSON, "read")),
            answer(3, Outcome(WRONG, OutcomeBy.RULES, "read")),
            answer(4, Outcome(WRONG, OutcomeBy.KNOWN, ANSWER)),
            answer(5, Outcome(REVIEW)),
        ],
        None,
    )
    assert (board.good, board.wrong, board.review) == (1, 3, 1)
    assert [(s.key, s.reached, s.good, s.broken) for s in board.steps] == [
        ("read", 5, 2, 2),
        ("score", 5, 2, 0),
        (ANSWER, 5, 1, 1),
    ]
    assert part_states(answer(2, Outcome(WRONG, OutcomeBy.PERSON, "score"))) == [
        PartState.GOOD,
        PartState.WRONG,
        PartState.AFTER,
    ]
    assert part_states(answer(2, Outcome(WRONG, OutcomeBy.PERSON))) == [
        PartState.UNSURE,
        PartState.UNSURE,
        PartState.WRONG,
    ]


def test_one_wrong_repeat_makes_the_case_wrong_and_open_cases_do_not_count() -> None:
    good, wrong = Outcome(GOOD), Outcome(WRONG)
    given = [answer(1, good), answer(1, wrong, repeat=2), answer(2, good), answer(2, None, repeat=2)]
    board = variant_board(given, None)
    assert (board.good, board.wrong, board.review) == (0, 1, 0)


def signals(*answers: StoredAnswer) -> set[tuple[SignalCode, str, tuple[int, ...]]]:
    return {(s.code, s.step, s.positions) for s in variant_board(answers, None).signals}


def test_strange_signs_need_nobody_to_mark() -> None:
    look = Outcome(REVIEW)
    assert signals(*(answer(n, look) for n in (1, 2, 3))) == set()
    # Every CV gets 75: strange. A template that gives the same is not.
    same = [
        answer(
            n, look, (part("t", "", "template", "Hi"), part("score", "", "llm", 75), part(ANSWER, "", "answer", str(n)))
        )
        for n in (1, 2, 3)
    ]
    assert signals(*same) == {(SignalCode.ALWAYS_THE_SAME, "score", (1, 2, 3))}
    assert signals(*same[:2]) == set()
    odd = (
        part("find", "", "knowledge", [], PartProblem.NOTHING_FOUND),
        part("x", "", "llm", ""),
        part(ANSWER, "", "answer", "A"),
    )
    assert signals(answer(4, look, odd)) == {
        (SignalCode.NOTHING_FOUND, "find", (4,)),
        (SignalCode.EMPTY, "x", (4,)),
    }


def test_a_short_result_that_changes_is_strange_and_a_long_text_is_not() -> None:
    look, long = Outcome(REVIEW), "words " * 30
    given = [answer(1, look, parts(score=n, answer=f"{long}{n}"), repeat=n) for n in (1, 2)]
    assert signals(*given) == {(SignalCode.CHANGES_EACH_TIME, "score", (1,))}


def test_cases_are_matched_with_the_last_run_by_themselves() -> None:
    good, wrong = Outcome(GOOD), Outcome(WRONG)
    before = [answer(n, o, case=CASES[n]) for n, o in ((1, wrong), (2, good), (3, wrong), (4, good))]
    # The first case was removed from the set, so every number moved.
    now = [answer(n - 1, o, case=CASES[n]) for n, o in ((2, wrong), (3, good), (4, good), (5, wrong))]
    last = EvaluationId(uuid4()), datetime(2026, 12, 27, tzinfo=UTC), before
    since = variant_board(now, last).since_last
    assert since is not None
    assert (since.better, since.broke, since.still_wrong) == ((2,), (1,), ())
