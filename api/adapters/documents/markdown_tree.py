"""Pandoc's document tree: what is taken out before a file is made, and the tables in it.

Pandoc's `--sandbox` stops it from reading files and the network, but raw code of the target format still passes: a
`{=typst}` block would run while the PDF is made. So the tree is cleaned here, whatever the target is.
"""

import re
from collections.abc import Iterator
from typing import Any

SAFE_LINK = re.compile(r"^(https?://|mailto:|#)", re.IGNORECASE)
LINE_BREAK = re.compile(r"^<br\s*/?>$", re.IGNORECASE)
WHOLE_NUMBER = re.compile(r"^-?(0|[1-9]\d{0,14})$")
DECIMAL = re.compile(r"^-?(0|[1-9]\d{0,11})\.\d{1,3}$")
EMPTY_ATTRIBUTES = ["", [], []]
PLAIN = {"Space": " ", "SoftBreak": " ", "LineBreak": "\n"}
CONTENT_SECOND = frozenset({"Code", "CodeBlock", "Math", "Link", "Span", "Quoted"})
"""Elements whose first part says how they look, not what they say."""


def cleaned(node: Any) -> Any:
    """The tree without raw code, images (their description stays), and links to anything but the web and mail."""
    if isinstance(node, list):
        return [cleaned(item) for item in node if not _is_raw(item)]
    if not isinstance(node, dict):
        return node
    content: Any = node.get("c")
    match node.get("t"):
        case "RawInline":
            return {"t": "LineBreak"}
        case "Image":
            return {"t": "Span", "c": [EMPTY_ATTRIBUTES, cleaned(content[1])]}
        case "Link" if not SAFE_LINK.match(content[2][0]):
            return {"t": "Span", "c": [EMPTY_ATTRIBUTES, cleaned(content[1])]}
        case _:
            return {key: cleaned(value) for key, value in node.items()}


def _is_raw(node: Any) -> bool:
    """Raw code to drop. `<br>`, which tables need for a line break, is kept and becomes one."""
    if not isinstance(node, dict) or node.get("t") not in {"RawInline", "RawBlock"}:
        return False
    return node["t"] == "RawBlock" or not LINE_BREAK.match(node["c"][1])


def tables(tree: dict[str, Any]) -> Iterator[tuple[str, list[list[Any]]]]:
    """Each table under the text of the heading above it, header row first."""
    heading = ""
    for block in tree["blocks"]:
        if block["t"] == "Header":
            heading = _text(block["c"][2]).strip()
        elif block["t"] == "Table":
            _, _, _, head, bodies, foot = block["c"]
            rows = [*head[1], *(row for body in bodies for row in [*body[2], *body[3]]), *foot[1]]
            yield heading, [[_value(_text(cell[4]).strip()) for cell in row[1]] for row in rows]


def _text(node: Any) -> str:
    if isinstance(node, list):
        return "".join(_text(item) for item in node)
    if not isinstance(node, dict):
        return ""
    kind: str = node["t"]
    content: Any = node.get("c")
    if kind in PLAIN:
        return PLAIN[kind]
    if kind == "Str":
        return str(content)
    if kind in CONTENT_SECOND:
        inner = content[1]
        return inner if isinstance(inner, str) else _text(inner)
    return _text(content)


def _value(text: str) -> Any:
    """A number when the text is plainly one. A code with leading zeros, a long id, and `1.234,5` stay text."""
    if WHOLE_NUMBER.match(text):
        return int(text)
    return float(text) if DECIMAL.match(text) else text
