"""Turning Markdown into a file somebody can open (spec FI-01)."""

from enum import StrEnum
from typing import Protocol

from services.files.contracts import FilesError


class DocumentFormat(StrEnum):
    MARKDOWN = "md"
    HTML = "html"
    DOCX = "docx"
    PDF = "pdf"
    XLSX = "xlsx"
    """One sheet for each table of the text; the rest of the text is left out."""


class DocumentWriteError(FilesError):
    message = "The file could not be made from this text."


class NoTableError(DocumentWriteError):
    message = "The text has no table, so there is nothing to put in a spreadsheet."


class DocumentTooSlowError(DocumentWriteError):
    message = "Making the file took too long. Use a shorter text."


class DocumentWriter(Protocol):
    """Invariant: the text is data. Whatever it says, making the file reads no local file, sends no request, and runs
    no code of the text. Images and raw code of another format are left out."""

    def write(self, target: DocumentFormat, text: str, template: bytes | None = None) -> bytes:
        """`template` is a DOCX whose styles a DOCX takes over; other formats ignore it.

        Raises `DocumentWriteError`, `NoTableError` (XLSX), or `DocumentTooSlowError`."""
        ...
