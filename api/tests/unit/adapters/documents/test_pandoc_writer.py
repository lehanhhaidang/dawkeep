"""Files made from Markdown (spec FI-01), with the real Pandoc and Typst."""

import threading
import zipfile
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path
from typing import Any, cast

import pytest
from docx import Document
from openpyxl import load_workbook

from adapters.documents.pandoc_writer import PandocWriter
from adapters.readers.builtin import BuiltinReader
from services.files.documents import DocumentFormat, DocumentTooSlowError, NoTableError

WRITER = PandocWriter(timeout_seconds=60)
REPORT = """# Báo cáo quý: những điều đã đổi

Xin chào **Nguyễn Ưỡng**, hello.

| Tên | Số tiền |
|---|--:|
| Cà phê | 1500000 |
"""


def read(extension: str, data: bytes) -> str:
    return "\n".join(section.text for section in BuiltinReader().read(extension, data).sections)


@pytest.fixture
def requests() -> Iterator[tuple[str, list[str]]]:
    """An address on this machine, and the paths somebody asked it for."""
    seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append(self.path)
            self.send_response(404)
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", seen
    server.shutdown()


@pytest.mark.parametrize("target", [DocumentFormat.DOCX, DocumentFormat.PDF, DocumentFormat.HTML])
def test_text_and_tables_can_be_read_back(target: DocumentFormat) -> None:
    text = read(target.value, WRITER.write(target, REPORT))

    for part in ("Báo cáo quý", "Nguyễn Ưỡng", "Cà phê", "1500000"):
        assert part in text


def test_markdown_is_kept_as_it_is() -> None:
    assert WRITER.write(DocumentFormat.MARKDOWN, REPORT).decode() == REPORT


@pytest.mark.parametrize("target", [DocumentFormat.DOCX, DocumentFormat.PDF, DocumentFormat.HTML])
def test_the_text_cannot_read_files_or_send_requests(
    target: DocumentFormat, requests: tuple[str, list[str]], tmp_path: Path
) -> None:
    address, seen = requests
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET", encoding="utf-8")
    raw = "\n".join(
        f"```{{={name}}}\n{code}\n```\n"
        for name, code in (
            ("typst", f'#read("{secret.as_posix()}") RAWCODE'),
            ("openxml", "<w:p><w:r><w:t>RAWCODE</w:t></w:r></w:p>"),
            ("html", f'<img src="{address}/raw.png"> RAWCODE'),
        )
    )
    text = f"""Before `#read("x")`{{=typst}} ![a picture]({address}/a.png) ![local]({secret.as_posix()})

<img src="{address}/b.png"> <script>RAWCODE</script>

{raw}
[open]({secret.as_uri()}) After"""

    data = WRITER.write(target, text)

    content = read(target.value, data)
    assert "Before" in content
    assert "After" in content
    assert "a picture" in content
    assert "TOPSECRET" not in content
    assert b"file:" not in data
    assert seen == []
    if target is DocumentFormat.DOCX:
        assert not [name for name in zipfile.ZipFile(BytesIO(data)).namelist() if "media" in name]
    if target is DocumentFormat.HTML:
        assert b"<img" not in data
        assert b"<script>RAWCODE" not in data


def test_each_table_becomes_a_sheet_named_by_its_heading() -> None:
    text = """# Doanh thu: Q1/Q2

| Mã | Tiền | Ghi chú |
|---|---|---|
| 007 | 12.5 | =1+1 |

## Doanh thu: Q1/Q2

| A |
|---|
| -3 |
"""

    book = load_workbook(BytesIO(WRITER.write(DocumentFormat.XLSX, text)))

    first, second = book.worksheets
    assert first.title == "Doanh thu Q1 Q2"
    assert second.title == "Doanh thu Q1 Q21"
    assert [[cell.value for cell in row] for row in first.iter_rows()] == [
        ["Mã", "Tiền", "Ghi chú"],
        ["007", 12.5, "=1+1"],
    ]
    assert first["C2"].data_type == "s"
    assert second["A2"].value == -3


def test_a_spreadsheet_needs_a_table() -> None:
    with pytest.raises(NoTableError):
        WRITER.write(DocumentFormat.XLSX, "Only text")


def test_a_line_break_in_a_cell_is_kept() -> None:
    data = WRITER.write(DocumentFormat.XLSX, "| A |\n|---|\n| one<br>two |\n")

    assert load_workbook(BytesIO(data)).worksheets[0]["A2"].value == "one\ntwo"


def test_a_docx_takes_the_styles_of_a_template() -> None:
    template = Document()
    cast(Any, template.styles["Heading 1"]).font.name = "Courier New"
    template.add_paragraph("Text of the template")
    held = BytesIO()
    template.save(held)

    made = Document(BytesIO(WRITER.write(DocumentFormat.DOCX, "# Title", held.getvalue())))

    assert cast(Any, made.styles["Heading 1"]).font.name == "Courier New"
    assert [p.text for p in made.paragraphs] == ["Title"]


def test_a_slow_conversion_is_ended() -> None:
    with pytest.raises(DocumentTooSlowError):
        PandocWriter(timeout_seconds=0.001).write(DocumentFormat.DOCX, REPORT)
