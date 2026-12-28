"""The program a workflow's Code step runs, built around the code a person wrote (spec W13).

Pure text: nothing here runs or parses that code. Every sandbox runs the same two parts, one after the other: the
code as a function, then the call. The data never becomes part of the code: a provider hands it over as the values
`ITEMS` and `INPUTS`, and takes the answer from `RESULT`.
"""

import io
import json
import re
import tokenize
from dataclasses import dataclass
from typing import Any

ITEMS = "_dawkeep_items"
INPUTS = "_dawkeep_inputs"
RESULT = "_dawkeep_result"
SOURCE_NAME = "<python-input-0>"
"""How a traceback names the code. Monty names its first snippet so."""
_FUNCTION = "_dawkeep_step"
_INDENT = "    "
_HEAD_LINES = 1
_FRAME = re.compile(r'^  File "(?P<name>[^"]*)", line (?P<line>\d+)(?:, in (?P<function>.+))?$')

_CALL = f"""\
import json as _dawkeep_json
_dawkeep_given = _dawkeep_json.loads({INPUTS})
_dawkeep_rows = _dawkeep_json.loads({ITEMS})
_dawkeep_answers = []
_dawkeep_problem = None
for _dawkeep_row in {{rows}}:
    _dawkeep_value = {_FUNCTION}(_dawkeep_row, _dawkeep_given)
    try:
        _dawkeep_answers.append(_dawkeep_json.dumps(_dawkeep_value, ensure_ascii=False))
    except (TypeError, ValueError, RecursionError) as _dawkeep_error:
        _dawkeep_problem = str(_dawkeep_error)
        break
if _dawkeep_problem is None:
    {RESULT} = '{{{{"answers": [' + ', '.join(_dawkeep_answers) + ']}}}}'
else:
    {RESULT} = _dawkeep_json.dumps({{{{'problem': _dawkeep_problem, 'at': len(_dawkeep_answers)}}}})
"""


@dataclass(frozen=True, slots=True)
class Program:
    definition: str
    call: str


class NotJsonError(ValueError):
    """The code gave back something JSON cannot hold. `at` counts the calls that worked before it."""

    def __init__(self, problem: str, at: int) -> None:
        super().__init__(problem)
        self.at = at


def program(code: str, *, each: bool) -> Program:
    """`each` calls the code once per item; otherwise once with all of them."""
    lines = code.splitlines()
    inside = _inside_strings(code)
    body = "\n".join(line if number in inside else _INDENT + line for number, line in enumerate(lines, 1))
    definition = f"def {_FUNCTION}(data, inputs):\n{body}\n{_INDENT}return None\n"
    return Program(definition, _CALL.format(rows="_dawkeep_rows" if each else "[_dawkeep_rows]"))


def answers(result: str) -> list[Any]:
    """What each call gave back. Raises `NotJsonError`, also for NaN and Infinity."""
    try:
        parsed = json.loads(result, parse_constant=_refuse)
    except RecursionError as error:
        raise NotJsonError("The value is nested too deeply.", 0) from error
    if "problem" in parsed:
        raise NotJsonError(parsed["problem"], parsed["at"])
    return parsed["answers"]


def own_error(error: str, code: str) -> str:
    """A traceback with only the frames of the person's code, at the line numbers they see in the editor."""
    last = max(len(code.splitlines()), 1)
    kept: list[str] = []
    skipping = False
    for line in error.splitlines():
        frame = _FRAME.match(line)
        if frame:
            skipping = frame["name"] != SOURCE_NAME
            if not skipping:
                kept.append(_place(frame, last))
        elif not line.startswith(" "):
            skipping = False
            if line != "Traceback (most recent call last):":
                kept.append(line)
        elif not skipping and line.strip("~^ "):  # Marks under the code only line up in a fixed-width font.
            kept.append(line)
    return "\n".join(kept)


def _place(frame: re.Match[str], last: int) -> str:
    number = min(max(int(frame["line"]) - _HEAD_LINES, 1), last)
    function = frame["function"]
    return f"Line {number}" + (f", in {function}" if function and function not in {_FUNCTION, "<module>"} else "")


def _inside_strings(code: str) -> set[int]:
    """Lines that begin inside a string, where added spaces would change its text. None for code that cannot be read;
    the interpreter reports what is wrong with it."""
    inside: set[int] = set()
    opened: list[int] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO("\n".join(code.splitlines())).readline):
            if token.type == tokenize.STRING:
                inside.update(range(token.start[0] + 1, token.end[0] + 1))
            elif token.type == tokenize.FSTRING_START:
                opened.append(token.start[0])
            elif token.type == tokenize.FSTRING_END:
                inside.update(range(opened.pop() + 1, token.end[0] + 1))
    except (tokenize.TokenError, SyntaxError):
        return set()
    return inside


def _refuse(constant: str) -> Any:
    raise NotJsonError(f"{constant} is not a JSON number.", 0)
