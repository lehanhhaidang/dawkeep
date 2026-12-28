"""Building a Code step's program and reading what comes back (spec W13)."""

import ast

import pytest

from services.sandbox.program import NotJsonError, answers, own_error, program

MULTILINE = '''text = """one
  two
three"""
name = f"""a
{text}
  b"""
return {"text": text, "name": name}'''


def test_multi_line_strings_keep_their_text() -> None:
    names: dict = {}
    exec(program(MULTILINE, each=False).definition, names)  # noqa: S102 - the test's own code, to see what it means

    given = names["_dawkeep_step"]([], {})

    assert given == {"text": "one\n  two\nthree", "name": "a\none\n  two\nthree\n  b"}


@pytest.mark.parametrize("code", ["# only a note", "if data:\n\treturn 1", "x = 1\\\n + 2\r\nreturn x", "return 1"])
def test_ordinary_code_stays_valid(code: str) -> None:
    built = program(code, each=True)

    ast.parse(built.definition)
    ast.parse(built.call)


@pytest.mark.parametrize("code", ["x = '''", "x = (", "  bad\n indent", "f'''{", "\x00"])
def test_code_that_cannot_be_read_is_left_for_the_interpreter(code: str) -> None:
    assert program(code, each=False).definition.startswith("def ")


def test_errors_name_only_the_persons_lines() -> None:
    error = """Traceback (most recent call last):
  File "<python-input-1>", line 7, in <module>
    _dawkeep_value = _dawkeep_step(_dawkeep_row, _dawkeep_given)
                     ~~~~~
  File "<python-input-0>", line 4, in _dawkeep_step
    return f(0)
           ~~~~
  File "<python-input-0>", line 9, in f
    return 1 / n
ZeroDivisionError: division by zero"""

    shown = own_error(error, "a\nb\nc\nd")

    assert shown == "Line 3\n    return f(0)\nLine 4, in f\n    return 1 / n\nZeroDivisionError: division by zero"
    assert own_error("The program is too long.", "a") == "The program is too long."


def test_answers_are_strict_json() -> None:
    assert answers('{"answers": [1, null]}') == [1, None]
    with pytest.raises(NotJsonError, match="NaN is not a JSON number"):
        answers('{"answers": [NaN]}')
    with pytest.raises(NotJsonError) as failed:
        answers('{"problem": "no", "at": 2}')
    assert failed.value.at == 2
