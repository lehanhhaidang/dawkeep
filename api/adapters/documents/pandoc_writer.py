"""`DocumentWriter` with Pandoc, and Typst for PDF. The approach is Markdown Exporter's (Apache-2.0):
https://github.com/bowenliang123/markdown-exporter

Both run as their own process, so a time limit really ends them.
"""

import json
import logging
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pypandoc

from adapters.documents.markdown_tree import cleaned, tables
from adapters.workflows.spreadsheets import Spreadsheets
from services.files.checks import check_unpacked_size
from services.files.documents import DocumentFormat, DocumentTooSlowError, DocumentWriteError, NoTableError

logger = logging.getLogger(__name__)

READ_AS = "gfm-raw_html-raw_attribute+hard_line_breaks"
MEMORY = ("+RTS", "-M512M", "-RTS")
FONTS = b'"Libertinus Serif", "Noto Serif CJK SC", "Noto Sans CJK SC"'
"""The first is built into Typst and covers Vietnamese and English; the others are looked for on the system."""
FONT_SLOT = "dawkeep-fonts"
"""Pandoc's template takes one font and would join several names into one."""
TYPST = """\
import sys, typst
sys.stdout.buffer.write(typst.compile(sys.stdin.buffer.read(), root=sys.argv[1]))
"""


@dataclass(frozen=True, slots=True)
class PandocWriter:
    timeout_seconds: float

    def write(self, target: DocumentFormat, text: str, template: bytes | None = None) -> bytes:
        if target is DocumentFormat.MARKDOWN:
            return text.encode()
        try:
            tree = cleaned(json.loads(self._pandoc(text.encode(), READ_AS, "json")))
            if target is DocumentFormat.XLSX:
                return _workbook(tree)
            source = json.dumps(tree).encode()
        except RecursionError as error:
            raise DocumentWriteError from error
        with TemporaryDirectory(prefix="dawkeep-document-") as folder:
            if target is DocumentFormat.PDF:
                look = ("--variable=papersize:a4", f"--variable=mainfont:{FONT_SLOT}")
                markup = self._pandoc(source, "json", "typst", "--standalone", *look)
                # The slot stands in the settings, which come before the text.
                markup = markup.replace(f'"{FONT_SLOT}"'.encode(), FONTS, 1)
                return self._run([sys.executable, "-c", TYPST, folder], markup)
            options = ["--standalone"]
            if target is DocumentFormat.HTML:
                options.append("--metadata=pagetitle:Document")
            elif template is not None:
                check_unpacked_size("docx", template)
                styles = Path(folder) / "styles.docx"
                styles.write_bytes(template)
                options.append(f"--reference-doc={styles}")
            return self._pandoc(source, "json", target.value, *options)

    def _pandoc(self, data: bytes, source: str, target: str, *options: str) -> bytes:
        base = [pypandoc.get_pandoc_path(), *MEMORY, "--sandbox", f"--from={source}", f"--to={target}"]
        return self._run([*base, *options, "--output=-"], data)

    def _run(self, command: Sequence[str], data: bytes) -> bytes:
        try:
            # A fixed program with fixed options; the text only goes in as input.
            done = subprocess.run(command, input=data, capture_output=True, timeout=self.timeout_seconds, check=True)
        except subprocess.TimeoutExpired as error:
            raise DocumentTooSlowError from error
        except subprocess.CalledProcessError as error:
            # Its message may quote the text, which is not ours to log.
            logger.warning("Making a file failed with exit code %s", error.returncode)
            raise DocumentWriteError from error
        return done.stdout


def _workbook(tree: dict[str, Any]) -> bytes:
    found = list(tables(tree))
    if not found:
        raise NoTableError
    return Spreadsheets().write_sheets(found)
