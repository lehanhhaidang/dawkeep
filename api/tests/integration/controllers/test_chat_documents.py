"""Files people send for an agent to read, end to end: real PostgreSQL and files, and a model that records what it reads
(spec FI-01)."""

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import pypdfium2
import pytest
from docx import Document
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from adapters.agent_runtime.pydantic_ai_runner import PydanticAIChatRunner
from libs.clock import utcnow
from libs.outbound_http import GuardedOutboundHttp, OutboundPolicy
from tests.integration.controllers.test_chat_images import allow_images, ask, upload, visitor
from tests.integration.controllers.test_widget_chat import OWNER, InlineQueue, ready_app, widget_token

type Auth = dict[str, str]


class Reader:
    """What the model read in each request."""

    def __init__(self, client: TestClient) -> None:
        self.read: list[str] = []

        async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
            parts = [p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart)]
            self.read.append("\n---\n".join(str(content) for content in parts))
            yield "Read it."

        services: Any = client.app.state.services  # pyrefly: ignore[missing-attribute]
        runner = PydanticAIChatRunner(
            lambda *_: FunctionModel(stream_function=stream), GuardedOutboundHttp(OutboundPolicy())
        )
        worker = replace(services.chat_runs, model=runner)
        client.app.state.services = replace(  # pyrefly: ignore[missing-attribute]
            services, chat=replace(services.chat, queue=InlineQueue(worker)), chat_runs=worker
        )


def allow_documents(client: TestClient, app: dict, **settings: object) -> None:
    client.post("/console/api/login", json={"email": OWNER["email"], "password": OWNER["password"]})
    body = {"name": app["name"], "model": app["model"], "documents": {"enabled": True, **settings}}
    headers = {"X-CSRF-Token": client.cookies["csrf_token"]}
    changed = client.put(f"/console/api/apps/{app['id']}", json=body, headers=headers)
    assert changed.json()["documents"]["enabled"], changed.text
    client.cookies.clear()


def send(client: TestClient, auth: Auth, name: str, data: bytes) -> Any:
    return client.post("/widget/api/documents", files={"file": (name, data)}, headers=auth)


def stored(client: TestClient, auth: Auth, name: str, data: bytes) -> str:
    response = send(client, auth, name, data)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def word(text: str) -> bytes:
    document, held = Document(), BytesIO()
    document.add_paragraph(text)
    document.save(held)
    return held.getvalue()


def scan() -> bytes:
    pdf, held = pypdfium2.PdfDocument.new(), BytesIO()
    pdf.new_page(200, 200)
    pdf.save(held)
    return held.getvalue()


@pytest.fixture
def world(client: TestClient) -> tuple[dict, Auth, Reader]:
    app = ready_app(client)
    allow_documents(client, app)
    return app, widget_token(client, app), Reader(client)


def test_the_agent_reads_a_file_now_and_in_the_next_turn(client: TestClient, world) -> None:
    _, auth, reader = world
    file_id = stored(client, auth, "Hợp đồng.docx", word("Giá là 500 đồng."))

    started = ask(client, auth, "How much?", document_ids=[file_id])

    assert reader.read[0].startswith("How much?")
    assert '<user_file name="Hợp đồng.docx">\nGiá là 500 đồng.' in reader.read[0]
    conversation = started["conversation_id"]
    ask(client, auth, "Sure?", conversation_id=conversation)
    assert "Giá là 500 đồng." in reader.read[1]
    assert reader.read[1].endswith("Sure?")
    history = client.get(f"/widget/api/conversations/{conversation}/messages", headers=auth).json()["messages"]
    assert history[0]["documents"] == [{"id": file_id, "name": "Hợp đồng.docx"}]
    assert (history[0]["query"], history[0]["images"], history[0]["files"]) == ("How much?", [], [])


def test_a_file_is_sent_once_and_only_by_its_owner(client: TestClient, world) -> None:
    app, auth, _ = world
    file_id = stored(client, auth, "a.txt", b"one")
    body = {"query": "Read", "document_ids": [file_id]}

    stolen = client.post("/widget/api/chat", json=body, headers=visitor(client, app))
    ask(client, auth, "Read", document_ids=[file_id])
    again = client.post("/widget/api/chat", json=body, headers=auth)

    for refused in (stolen, again):
        assert (refused.status_code, refused.json()["code"]) == (404, "document_not_found")


def test_refused_files(client: TestClient, world) -> None:
    app, auth, _ = world
    allow_documents(client, app, max_mb=1, max_documents=1)

    def code(name: str, data: bytes) -> tuple[int, str]:
        response = send(client, auth, name, data)
        return response.status_code, response.json()["code"]

    assert code("scan.pdf", scan()) == (422, "document_has_no_text")
    assert code("run.exe", b"MZ") == (415, "document_type_not_allowed")
    assert code("fake.pdf", b"not a pdf") == (422, "document_unreadable")
    assert code("big.txt", b"x" * (1024 * 1024 + 1)) == (413, "document_too_large")
    two = [stored(client, auth, f"{n}.txt", b"x") for n in range(2)]
    many = client.post("/widget/api/chat", json={"query": "Read", "document_ids": two}, headers=auth)
    assert many.json()["code"] == "too_many_documents"
    assert client.delete(f"/widget/api/documents/{two[0]}", headers=auth).status_code == 204
    assert client.delete(f"/widget/api/documents/{two[0]}", headers=auth).status_code == 404


def test_files_are_off_until_an_admin_turns_them_on(client: TestClient) -> None:
    auth = widget_token(client, ready_app(client))

    assert not client.get("/widget/api/document-settings", headers=auth).json()["enabled"]
    assert send(client, auth, "a.txt", b"x").json()["code"] == "documents_not_allowed"


def test_a_file_is_no_image_and_an_image_no_file(client: TestClient, world) -> None:
    app, auth, _ = world
    client.post("/console/api/login", json={"email": OWNER["email"], "password": OWNER["password"]})
    allow_images(client, {**app, "model": app["model"]})
    image = upload(client, auth)
    allow_documents(client, app)
    file_id = stored(client, auth, "a.txt", b"x")

    as_file = client.post("/widget/api/chat", json={"query": "x", "document_ids": [image]}, headers=auth)

    assert as_file.json()["code"] == "document_not_found"
    assert client.get(f"/widget/api/images/{file_id}", headers=auth).status_code == 404


def test_a_long_file_is_cut_and_an_unsent_one_deleted(client: TestClient, world, tmp_path: Path) -> None:
    _, auth, reader = world
    services: Any = client.app.state.services  # pyrefly: ignore[missing-attribute]
    client.app.state.services = replace(  # pyrefly: ignore[missing-attribute]
        services, chat_documents=replace(services.chat_documents, max_chars=10)
    )
    ask(client, auth, "Read", document_ids=[stored(client, auth, "a.txt", b"0123456789ABC")])
    assert "0123456789\n[result cut" in reader.read[0]
    assert "ABC" not in reader.read[0]

    stored(client, auth, "b.txt", b"unsent")
    later = replace(services.chat_images, clock=lambda: utcnow() + timedelta(days=2))
    assert later.purge() == 1
