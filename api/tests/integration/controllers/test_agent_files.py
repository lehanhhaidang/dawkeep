"""An agent hands the person it talks to a file (spec FI-01): real PostgreSQL, files, Pandoc, and a scripted model."""

import json
from collections.abc import AsyncIterator
from dataclasses import replace
from io import BytesIO
from typing import Any
from uuid import UUID

from docx import Document
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from adapters.agent_runtime.pydantic_ai_runner import PydanticAIChatRunner
from libs.outbound_http import GuardedOutboundHttp, OutboundPolicy
from services.chat.contracts import NewRun, RunId
from services.files.documents import DocumentFormat
from tests.integration.controllers.test_approvals import World
from tests.integration.controllers.test_widget_chat import InlineQueue

REPORT = {"filename": "Báo cáo", "format": "docx", "content": "# Quý 1\n\nXin chào."}


class FileWorld(World):
    """The same app with the file tool, and a model that makes `files` and then answers."""

    def __init__(self, client: TestClient, files: list[dict[str, str]], mode: str = "allow") -> None:
        self.files = files
        super().__init__(client)
        self._post(self.tools, {"tool": "create_file", "policy": {"mode": mode}})

    def _install(self, calls: int) -> None:
        super()._install(calls)

        async def stream(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str | DeltaToolCalls]:
            returns = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
            if not returns:
                yield {
                    n: DeltaToolCall("create_file", json_args=json.dumps(args), tool_call_id=f"f{n}")
                    for n, args in enumerate(self.files)
                }
                return
            self.told.append([str(p.content) for p in returns])
            yield "Here it is."

        runner = PydanticAIChatRunner(
            lambda *_: FunctionModel(stream_function=stream), GuardedOutboundHttp(OutboundPolicy())
        )
        worker = replace(self.services.chat_runs, model=runner)
        chat = replace(self.services.chat, queue=InlineQueue(worker))
        self.client.app.state.services = replace(  # pyrefly: ignore[missing-attribute]
            self.services, chat=chat, chat_runs=worker
        )

    def read(self, file_id: str, user: str = "an") -> Any:
        return self.client.get(f"/v1/chat/files/{file_id}?external_user_id={user}", headers=self.key)


def test_the_answer_comes_with_a_file_only_its_owner_can_read(client: TestClient) -> None:
    world = FileWorld(client, [REPORT])

    answer = world.ask()

    [file] = answer["files"]
    assert (answer["answer"], file["name"]) == ("Here it is.", "Báo cáo.docx")
    events = world.events(answer["run_id"])
    assert [e for _, e, _ in events][-4:] == ["tool_call_finished", "files", "text_delta", "message_end"]
    assert next(data for _, e, data in events if e == "files")["files"] == [file]
    assert world.run(answer["run_id"])["files"] == [file]
    listed = client.get(
        f"/v1/conversations/{answer['conversation_id']}/messages?external_user_id=an", headers=world.key
    ).json()["messages"]
    assert (listed[0]["files"], listed[0]["images"]) == ([file], [])

    got = world.read(file["id"])
    assert [p.text for p in Document(BytesIO(got.content)).paragraphs] == ["Quý 1", "Xin chào."]
    assert len(got.content) == file["size_bytes"]
    assert got.headers["content-disposition"].startswith("attachment;")
    assert got.headers["content-type"] == "application/octet-stream"
    assert got.headers["x-content-type-options"] == "nosniff"
    other = world.read(file["id"], user="binh")
    assert (other.status_code, other.json()["code"]) == (404, "file_not_found")
    assert "Báo cáo.docx" in world.told[0][0]


def test_two_files_at_once_and_a_bad_one(client: TestClient) -> None:
    table = {"filename": "a.xlsx", "format": "xlsx", "content": "| A |\n|---|\n| 1 |"}
    world = FileWorld(client, [REPORT, table, {**table, "content": "no table"}, {**REPORT, "filename": "../x"}])

    answer = world.ask()

    assert sorted(file["name"] for file in answer["files"]) == ["Báo cáo.docx", "a.xlsx"]
    said = "\n".join(world.told[0])
    assert "has no table" in said
    assert "cannot contain" in said


def test_nothing_is_made_before_the_approval(client: TestClient) -> None:
    world = FileWorld(client, [REPORT], mode="approval")

    waiting = world.ask()

    assert (waiting["status"], waiting["files"]) == ("waiting", [])
    world.decide(waiting["input_required"][0]["request_id"], "approve")
    world.work()
    assert [file["name"] for file in world.run(waiting["run_id"])["files"]] == ["Báo cáo.docx"]


def test_what_an_agent_makes_as_a_tool_goes_to_the_run_a_person_started(client: TestClient) -> None:
    world = FileWorld(client, [REPORT])
    first = world.ask()
    chats: Any = world.services.chat_runs.nested
    run = world.services.chat_runs.runs.load(RunId(UUID(first["run_id"])))
    assert run is not None
    inner = chats.create_run(
        run.owner, chats.start_conversation(run.owner, None), NewRun(query="x", variables={}, parent_run_id=run.run_id)
    )

    files = world.services.made_files
    files.make(run.owner.workspace_id, inner, "Inner", DocumentFormat.MARKDOWN, "Hi")

    assert files.of_run(inner) == ()
    assert [file["name"] for file in world.run(first["run_id"])["files"]] == ["Báo cáo.docx", "Inner.md"]


def test_a_later_turn_does_not_take_the_file_for_an_image(client: TestClient) -> None:
    world = FileWorld(client, [REPORT])
    first = world.ask()
    run = world.services.chat_runs.runs.load(RunId(UUID(first["run_id"])))
    assert run is not None
    assert run.attachment_file_ids == ()

    body = {"query": "Again", "external_user_id": "an", "conversation_id": first["conversation_id"]}
    second = client.post("/v1/chat/messages", json=body, headers=world.key)

    assert second.json()["status"] == "succeeded", second.text
