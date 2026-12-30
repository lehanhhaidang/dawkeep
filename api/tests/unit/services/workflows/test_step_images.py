"""LLM and Agent steps show images from earlier steps to a model (spec VI-01)."""

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from domain.workflows.nodes import settings_problems
from enums.workflows import NodeType
from libs.caller import AppId, DeploymentId, EndUserId, WorkspaceId
from services.chat.contracts import ImageTypeNotAllowedError, Owner
from services.workflows.agents import AgentChannel, WorkflowAgentService
from services.workflows.resources import FileRef
from services.workflows.run_contracts import (
    AgentState,
    ModelAnswer,
    NodeFailedError,
    NodeWaitingError,
    StepImage,
    WorkflowRunId,
)
from services.workflows.step_contracts import Step, StepTools
from services.workflows.steps import MAX_FILES, run_step

PNG = b"\x89PNG\r\n\x1a\n"
WORKSPACE = WorkspaceId(uuid4())
CHART, NOTES = {"file_id": str(uuid4())}, {"file_id": str(uuid4())}


class Models:
    def __init__(self) -> None:
        self.images: list[StepImage] = []

    def complete(self, workspace_id: Any, model: Any, instructions: str, message: str, images: Any = ()) -> ModelAnswer:
        self.images = list(images)
        return ModelAnswer("A chart.", 1, 1)


class Files:
    def read(self, workspace_id: WorkspaceId, key: UUID) -> tuple[Any, bytes]:
        found = {CHART["file_id"]: ("chart.png", PNG), NOTES["file_id"]: ("notes.txt", b"hello")}
        name, data = found[str(key)]
        return SimpleNamespace(name=name), data


def step(kind: NodeType, images: str, value: Any, **settings: Any) -> Step:
    return Step(
        kind=kind,
        settings={"model": {"provider": "p", "model": "m"}, "message": "Look", "images": images, **settings},
        scope={"draw": value},
        workspace_id=WORKSPACE,
        run_id=WorkflowRunId(uuid4()),
        key="look",
        attempt=1,
        earlier={},
    )


def tools(**parts: Any) -> StepTools:
    return cast(StepTools, SimpleNamespace(**{"resources": Files(), **parts}))


@pytest.mark.parametrize(
    ("images", "value"),
    [
        ("{{draw.file}}", {"file": CHART}),
        ("{{draw.items}}", {"items": [{"json": {"file": CHART}}]}),
        ("{{draw}}", CHART),
    ],
)
def test_an_llm_step_shows_a_file_or_the_items_of_a_step(images: str, value: Any) -> None:
    models = Models()
    run_step(step(NodeType.LLM, images, value), tools(models=models))
    assert models.images == [StepImage("chart.png", "image/png", PNG)]


@pytest.mark.parametrize(
    ("value", "code"), [(NOTES, "image_unsupported"), ("text", "file_required"), ([CHART] * 11, "too_many_files")]
)
def test_what_is_no_image_fails_before_the_model_is_paid(value: Any, code: str) -> None:
    assert MAX_FILES == 10
    models = Models()
    with pytest.raises(NodeFailedError) as failed:
        run_step(step(NodeType.LLM, "{{draw}}", value), tools(models=models))
    assert failed.value.code == code


class Agents:
    def __init__(self) -> None:
        self.images: Any = None

    def create(self, workspace_id: Any, agent_id: UUID, message: str, run_id: UUID, images: Any = ()) -> UUID:
        self.images = images
        return run_id


def test_an_agent_step_hands_its_images_to_the_agent() -> None:
    agents = Agents()
    asked = step(NodeType.AGENT, "{{draw}}", CHART, mode="use", agent_id=str(uuid4()))
    with pytest.raises(NodeWaitingError):
        run_step(asked, tools(agents=agents))
    assert agents.images == [StepImage("chart.png", "image/png", PNG)]


def test_the_files_an_agent_made_become_files_of_the_run() -> None:
    saved: list[tuple[str, bytes]] = []

    class Done:
        def state(self, chat_run_id: UUID) -> AgentState:
            return AgentState(finished=True, answer="Here", files=(("a.docx", b"PK"),))

    class Kept:
        def save(self, workspace: Any, run: Any, name: str, data: bytes) -> FileRef:
            saved.append((name, data))
            return FileRef(file_id=uuid4(), name=name, mime="x/y", size=len(data), expires_at=datetime.now(UTC))

    waited = replace(step(NodeType.AGENT, "", None, mode="use"), earlier={"chat_run_id": str(uuid4())})

    result = run_step(waited, tools(agents=Done(), resources=Kept()))

    assert saved == [("a.docx", b"PK")]
    assert [entry["file"]["name"] for entry in result.outputs["files"]] == ["a.docx"]


class Store:
    def __init__(self, takes_images: bool) -> None:
        owner = Owner(WORKSPACE, AppId(uuid4()), DeploymentId(uuid4()), EndUserId(uuid4()))
        self.made = AgentChannel(owner, takes_images)

    def channel(self, workspace_id: Any, app_id: UUID) -> AgentChannel:
        return self.made


class Chats:
    def __init__(self) -> None:
        self.created: list[Any] = []

    def load(self, run_id: Any) -> None:
        return None

    def start_conversation(self, owner: Any, title: Any) -> UUID:
        return uuid4()

    def create_run(self, owner: Any, conversation: Any, run: Any) -> UUID:
        self.created.append(run)
        return run.id


class Copies:
    def __init__(self, error: Exception | None = None) -> None:
        self.error, self.id = error, uuid4()

    def add(self, owner: Any, upload: Any) -> UUID:
        if self.error:
            raise self.error
        return self.id


def service(chats: Chats, copies: Copies, *, takes_images: bool) -> WorkflowAgentService:
    parts: dict[str, Any] = dict.fromkeys(("queue", "prompts", "attachments", "tools", "new_id", "stop_flags"))
    return WorkflowAgentService(store=Store(takes_images), nested=chats, runs=chats, images=copies, **parts)  # pyrefly: ignore[bad-argument-type]


def test_the_run_of_an_agent_step_carries_copies_of_the_images() -> None:
    chats, copies = Chats(), Copies()
    image = StepImage("chart.png", "image/png", PNG)
    service(chats, copies, takes_images=True).create(WORKSPACE, uuid4(), "Look", uuid4(), [image])
    assert chats.created[0].attachment_file_ids == (copies.id,)


@pytest.mark.parametrize(
    ("takes_images", "error", "code"),
    [(False, None, "agent_images_off"), (True, ImageTypeNotAllowedError(), "image_not_stored")],
)
def test_an_agent_that_takes_no_image_fails_the_step(takes_images: bool, error: Any, code: str) -> None:
    chats = Chats()
    with pytest.raises(NodeFailedError) as failed:
        service(chats, Copies(error), takes_images=takes_images).create(
            WORKSPACE, uuid4(), "Look", uuid4(), [StepImage("a.png", "image/png", PNG)]
        )
    assert (failed.value.code, chats.created) == (code, [])


def test_the_images_setting_is_a_text() -> None:
    settings = {"model": {"provider": "p", "model": "m"}, "message": "Look"}
    assert "images" in list(settings_problems(NodeType.LLM, settings | {"images": 3}))
    assert "images" not in list(settings_problems(NodeType.LLM, settings | {"images": "{{draw.file}}"}))
