"""Spreadsheet conversion. Preserve strings as data, never workbook expressions."""

import re
from collections.abc import Iterator, Sequence
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils.exceptions import InvalidFileException

from services.workflows.run_contracts import NodeFailedError

NOT_IN_A_NAME = re.compile(r"[\[\]:*?/\\\x00-\x1f]")
MAX_SHEET_NAME = 28
"""Excel allows 31; the rest is for the number of a repeated name."""


class Spreadsheets:
    def read(self, raw: bytes) -> Iterator[tuple[str, list[Any]]]:
        try:
            book = load_workbook(BytesIO(raw), read_only=True, data_only=True, keep_links=False)
            try:
                for sheet in book.worksheets:
                    for row in sheet.iter_rows(values_only=True):
                        yield sheet.title, list(row)
            finally:
                book.close()
        except (InvalidFileException, KeyError, ValueError, IndexError) as error:
            raise NodeFailedError("invalid_workbook") from error

    def write(self, rows: list[list[Any]], name: str = "") -> bytes:
        return self.write_sheets([(name, rows)])

    def write_sheets(self, sheets: Sequence[tuple[str, list[list[Any]]]]) -> bytes:
        """One sheet for each `(name, rows)`. A name is made to fit what Excel allows, and is unique."""
        book = Workbook(write_only=True)
        for name, rows in sheets:
            # openpyxl numbers a name that is taken already.
            sheet = book.create_sheet(_sheet_name(name))
            for row in rows:
                cells = []
                for value in row:
                    cell = WriteOnlyCell(sheet, value=value)
                    if isinstance(value, str):
                        cell.data_type = "s"
                    cells.append(cell)
                sheet.append(cells)
        out = BytesIO()
        book.save(out)
        return out.getvalue()


def _sheet_name(name: str) -> str | None:
    """None lets the library choose. Excel refuses these characters, an apostrophe at either end, and long names."""
    cut = " ".join(NOT_IN_A_NAME.sub(" ", name).split())[:MAX_SHEET_NAME].strip(" '")
    return cut or None
