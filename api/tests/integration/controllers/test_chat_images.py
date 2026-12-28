"""Images in chat end to end: real PostgreSQL and files, a scripted model that records what it is shown (spec VI-01)."""

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import BinaryContent, ModelMessage, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from adapters.agent_runtime.pydantic_ai_runner import PydanticAIChatRunner
from libs.clock import utcnow
from libs.outbound_http import GuardedOutboundHttp, OutboundPolicy
from models import ChatFile, MessageAttachment
from tests.integration.controllers.test_widget_chat import (
    HOST_ORIGIN,
    OWNER,
    InlineQueue,
    ready_app,
    sse,
    widget_token,
)

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
GIF = b"GIF89a" + bytes(40)


class Eyes:
    """What the model was shown in each request: the bytes of the images."""

    def __init__(self) -> None:
        self.seen: list[list[bytes]] = []

    def use(self, client: TestClient) -> None:
        async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
            parts = [p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart)]
            self.seen.append([c.data for content in parts for c in content if isinstance(c, BinaryContent)])
            yield "I see it."

        services: Any = client.app.state.services  # pyrefly: ignore[missing-attribute]
        runner = PydanticAIChatRunner(
            lambda *_: FunctionModel(stream_function=stream), GuardedOutboundHttp(OutboundPolicy())
        )
        worker = replace(services.chat_runs, model=runner)
        client.app.state.services = replace(  # pyrefly: ignore[missing-attribute]
            services, chat=replace(services.chat, queue=InlineQueue(worker)), chat_runs=worker
        )


def allow_images(client: TestClient, app: dict, **settings: object) -> None:
    client.post("/console/api/login", json={"email": OWNER["email"], "password": OWNER["password"]})
    body = {"name": app["name"], "model": app["model"], "images": {"enabled": True, **settings}}
    changed = client.put(
        f"/console/api/apps/{app['id']}", json=body, headers={"X-CSRF-Token": client.cookies["csrf_token"]}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["images"]["enabled"]
    client.cookies.clear()


def upload(client: TestClient, auth: dict[str, str], data: bytes = PNG, name: str = "cat.png") -> str:
    response = client.post("/widget/api/images", files={"file": (name, data)}, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def ask(client: TestClient, auth: dict[str, str], query: str, **body: object) -> dict:
    frames = sse(client.post("/widget/api/chat", json={"query": query, **body}, headers=auth).text)
    assert frames[-1][1] == "message_end", frames[-1]
    return frames[1][2]


def visitor(client: TestClient, app: dict) -> dict[str, str]:
    body = {
        "app_code": app["app_code"],
        "site_key": app["site_key"],
        "session_id": f"browser-{uuid4()}",
        "origin": HOST_ORIGIN,
    }
    token = client.post("/widget/api/session/anonymous", json=body).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def world(client: TestClient) -> tuple[dict, dict[str, str], Eyes]:
    app, eyes = ready_app(client), Eyes()
    allow_images(client, app)
    eyes.use(client)
    return app, widget_token(client, app), eyes


def test_an_image_is_shown_to_the_model_and_again_in_the_conversation(client: TestClient, world) -> None:
    _, auth, eyes = world
    assert client.get("/widget/api/image-settings", headers=auth).json() == {
        "enabled": True,
        "max_images": 3,
        "max_mb": 10,
    }
    first, second = upload(client, auth), upload(client, auth, GIF, "../wave.gif")

    started = ask(client, auth, "What are these?", image_ids=[first, second])
    ask(client, auth, "And now?", conversation_id=started["conversation_id"])

    assert eyes.seen == [[PNG, GIF], [PNG, GIF]]
    messages = client.get(f"/widget/api/conversations/{started['conversation_id']}/messages", headers=auth).json()
    assert [m["images"] for m in messages["messages"]] == [
        [{"id": first, "name": "cat.png"}, {"id": second, "name": "../wave.gif"}],
        [],
    ]
    shown = client.get(f"/widget/api/images/{second}", headers=auth)
    assert (shown.content, shown.headers["content-type"], shown.headers["x-content-type-options"]) == (
        GIF,
        "image/gif",
        "nosniff",
    )


def test_an_image_is_sent_once_and_only_by_its_owner(client: TestClient, world) -> None:
    app, auth, eyes = world
    other, image = visitor(client, app), upload(client, auth)

    for method, path, body in (
        ("GET", f"/widget/api/images/{image}", None),
        ("DELETE", f"/widget/api/images/{image}", None),
        ("POST", "/widget/api/chat", {"query": "Hi", "image_ids": [image]}),
    ):
        refused = client.request(method, path, json=body, headers=other)
        assert (refused.status_code, refused.json()["code"]) == (404, "image_not_found")

    ask(client, auth, "Look", image_ids=[image])
    again = client.post("/widget/api/chat", json={"query": "Hi", "image_ids": [image]}, headers=auth)
    assert (again.status_code, again.json()["code"]) == (404, "image_not_found")
    assert client.delete(f"/widget/api/images/{image}", headers=auth).status_code == 404
    assert len(eyes.seen) == 1


def test_refused_uploads(client: TestClient, world) -> None:
    app, auth, _ = world
    disguised = client.post("/widget/api/images", files={"file": ("a.png", b"<svg/>")}, headers=auth)
    assert (disguised.status_code, disguised.json()["code"]) == (415, "image_type_not_allowed")
    allow_images(client, app, max_mb=1)
    large = client.post("/widget/api/images", files={"file": ("a.png", PNG + bytes(1024 * 1024))}, headers=auth)
    assert (large.status_code, large.json()["code"]) == (413, "image_too_large")
    allow_images(client, app, enabled=True, max_images=1)
    both = [upload(client, auth), upload(client, auth)]
    many = client.post("/widget/api/chat", json={"query": "Hi", "image_ids": both}, headers=auth)
    assert (many.status_code, many.json()["code"]) == (422, "too_many_images")


def test_images_are_off_until_an_admin_turns_them_on(client: TestClient) -> None:
    app = ready_app(client)
    auth = widget_token(client, app)
    assert client.get("/widget/api/image-settings", headers=auth).json()["enabled"] is False
    refused = client.post("/widget/api/images", files={"file": ("a.png", PNG)}, headers=auth)
    assert (refused.status_code, refused.json()["code"]) == (403, "images_not_allowed")


def test_unused_images_are_deleted_after_a_day_with_their_bytes(
    client: TestClient, world, session_factory: sessionmaker[Session]
) -> None:
    _, auth, _ = world
    services: Any = client.app.state.services  # pyrefly: ignore[missing-attribute]
    root: Path = services.chat_images.files.root
    kept, unsent, deleted = (upload(client, auth) for _ in range(3))
    ask(client, auth, "Keep", image_ids=[kept])
    gone = ask(client, auth, "Delete", image_ids=[deleted])
    client.delete(f"/widget/api/conversations/{gone['conversation_id']}", headers=auth)

    assert services.chat_images.purge() == 0
    with session_factory.begin() as session:
        session.execute(update(ChatFile).values(created_at=utcnow() - timedelta(days=2)))
    assert services.chat_images.purge() == 2

    assert client.get(f"/widget/api/images/{kept}", headers=auth).content == PNG
    assert client.get(f"/widget/api/images/{unsent}", headers=auth).status_code == 404
    with session_factory() as session:
        assert session.scalar(select(func.count(ChatFile.id))) == 1
        assert session.scalar(select(func.count(MessageAttachment.id))) == 1
    assert len([f for f in root.rglob("chat/*") if f.is_file()]) == 1


def test_an_image_the_caller_removed_is_gone(client: TestClient, world) -> None:
    _, auth, _ = world
    image = upload(client, auth)
    assert client.delete(f"/widget/api/images/{image}", headers=auth).status_code == 204
    assert client.get(f"/widget/api/images/{image}", headers=auth).status_code == 404
