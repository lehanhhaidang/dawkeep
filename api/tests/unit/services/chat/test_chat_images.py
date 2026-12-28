"""Images of chat messages: who may send which, and what the model gets to see (spec VI-01)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from domain.images import ImageSettings, media_type_of
from enums.chat import ChatErrorCode, MessageStatus
from enums.providers import ProviderErrorKind
from libs.caller import AnonymousCaller, AppId, DeploymentId, EndUserId, WorkspaceId
from services.chat.contracts import (
    ChatConfig,
    ChatModelError,
    ImageNotFoundError,
    ImagesNotAllowedError,
    ImageStorageFullError,
    ImageTooLargeError,
    ImageTypeNotAllowedError,
    ModelImage,
    ModelRequest,
    ModelResult,
    TooManyImagesError,
    Turn,
    owner_of,
)
from services.chat.events import Usage
from services.chat.images import MAX_UNSENT, ChatImageService
from services.chat.memory import IMAGE_TOKENS, remembered, with_newest_images
from services.chat.service import ChatRunService, ChatService
from services.files.contracts import FileId, FileKey, StoredFileMissingError, Upload
from services.quotas.contracts import StorageQuotaReachedError
from tests.fakes.chat import (
    FixedConfig,
    FixedCredentials,
    FixedKnowledge,
    InMemoryChatStore,
    InMemoryEvents,
    MemoryStopFlags,
    RecordingQueue,
    ScriptedRunner,
)
from tests.fakes.rate_limits import OpenGate

PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def visitor() -> AnonymousCaller:
    return AnonymousCaller(WorkspaceId(uuid4()), AppId(uuid4()), DeploymentId(uuid4()), EndUserId(uuid4()))


class MemoryFiles:
    def __init__(self) -> None:
        self.data: dict[FileKey, bytes] = {}

    def save(self, key: FileKey, data: bytes) -> None:
        self.data[key] = data

    def load(self, key: FileKey) -> bytes:
        try:
            return self.data[key]
        except KeyError:
            raise StoredFileMissingError from None

    def delete(self, key: FileKey) -> None:
        self.data.pop(key, None)


class MemoryImages:
    def __init__(self, settings: ImageSettings) -> None:
        self.allowed, self.rows, self.full = settings, {}, False

    def settings(self, owner):
        return self.allowed

    def add(self, owner, file):
        if self.full:
            raise StorageQuotaReachedError
        file_id = FileId(uuid4())
        self.rows[file_id] = (owner, file.key)
        return file_id

    def unsent(self, owner):
        return {file_id for file_id, (holder, _) in self.rows.items() if holder == owner}

    def key(self, owner, file_id):
        holder, key = self.rows.get(file_id, (None, None))
        return key if holder == owner else None

    def key_in_workspace(self, workspace_id, file_id):
        holder, key = self.rows.get(file_id, (None, None))
        return key if holder and holder.workspace_id == workspace_id else None

    def remove_unsent(self, owner, file_id):
        key = self.key(owner, file_id)
        self.rows.pop(file_id, None) if key else None
        return key


class World:
    def __init__(self, settings: ImageSettings | None = None, runner=None, remembered_images: int = 4) -> None:
        self.store, self.files = MemoryImages(settings or ImageSettings(enabled=True)), MemoryFiles()
        self.images = ChatImageService(self.store, self.files, lambda: NOW, uuid4)  # pyrefly: ignore[bad-argument-type]
        self.runs, self.events, self.runner = InMemoryChatStore(), InMemoryEvents(), runner or ScriptedRunner()
        flags = MemoryStopFlags()
        self.chat = ChatService(
            conversations=self.runs,
            events=self.events,
            stop_flags=flags,
            queue=RecordingQueue(),
            gate=OpenGate(),
            waiter=self.events,
            images=self.images,
        )
        config = ChatConfig("Help.", 1, "p", "m", remembered_images=remembered_images)
        self.worker = ChatRunService(
            runs=self.runs,
            configs=FixedConfig(config),
            credentials=FixedCredentials(),
            model=self.runner,
            knowledge=FixedKnowledge(),
            events=self.events,
            stop_flags=flags,
            clock=lambda: NOW,
            images=self.images,
        )

    def ask(self, caller, text: str, images: Sequence[FileId] = (), conversation=None):
        started = self.chat.start(caller, conversation, text, image_ids=images)
        self.worker.execute(started.run_id)
        return started


@pytest.mark.parametrize(
    ("data", "found"),
    [
        (b"\xff\xd8\xff\xe0", "image/jpeg"),
        (PNG, "image/png"),
        (b"GIF89a", "image/gif"),
        (b"RIFF\x00\x00\x00\x00WEBP", "image/webp"),
        (b"RIFF\x00\x00\x00\x00WAVE", None),
        (b"<svg onload='x'>", None),
        (b"%PDF-1.7", None),
        (b"", None),
    ],
)
def test_the_type_of_an_image_comes_from_its_bytes(data: bytes, found: str | None) -> None:
    assert media_type_of(data) == found


def test_an_upload_is_refused_when_the_agent_does_not_allow_it() -> None:
    caller = visitor()
    for settings, data, error in (
        (ImageSettings(enabled=False), PNG, ImagesNotAllowedError),
        (ImageSettings(enabled=True, max_mb=1), PNG + bytes(1024 * 1024), ImageTooLargeError),
        (ImageSettings(enabled=True), b"MZ renamed", ImageTypeNotAllowedError),
    ):
        world = World(settings)
        with pytest.raises(error):
            world.images.upload(caller, Upload("photo.png", data))
        assert (world.store.rows, world.files.data) == ({}, {})


def test_a_full_workspace_keeps_no_bytes() -> None:
    world = World()
    world.store.full = True
    with pytest.raises(ImageStorageFullError):
        world.images.upload(visitor(), Upload("a.png", PNG))
    assert world.files.data == {}


def test_unsent_images_are_limited() -> None:
    world, caller = World(), visitor()
    for _ in range(MAX_UNSENT):
        world.images.upload(caller, Upload("a.png", PNG))
    with pytest.raises(TooManyImagesError):
        world.images.upload(caller, Upload("a.png", PNG))


def test_nobody_reads_removes_or_sends_the_image_of_someone_else() -> None:
    world, owner, other = World(), visitor(), visitor()
    image = world.images.upload(owner, Upload("a.png", PNG))

    for attempt in (
        lambda: world.images.open(other, image),
        lambda: world.images.discard(other, image),
        lambda: world.chat.start(other, None, "Hi", image_ids=[image]),
    ):
        with pytest.raises(ImageNotFoundError):
            attempt()
    assert world.runs.runs == {}
    assert world.runs.conversations == {}
    assert world.images.open(owner, image).data == PNG


def test_a_message_carries_at_most_the_allowed_images_each_once() -> None:
    world, caller = World(ImageSettings(enabled=True, max_images=2)), visitor()
    a, b, c = (world.images.upload(caller, Upload("a.png", PNG)) for _ in range(3))
    with pytest.raises(TooManyImagesError):
        world.chat.start(caller, None, "Hi", image_ids=[a, b, c])
    with pytest.raises(ImageNotFoundError):
        world.chat.start(caller, None, "Hi", image_ids=[a, a])


def test_the_model_gets_the_images_of_the_question() -> None:
    world, caller = World(), visitor()
    image = world.images.upload(caller, Upload("a.png", PNG))

    world.ask(caller, "What is this?", [image])

    assert world.runner.requests[-1].images == (ModelImage(str(image), "image/png", PNG),)


def _turns(*images: int) -> list[Turn]:
    return [Turn(f"q{i}", "a", image_ids=tuple(FileId(uuid4()) for _ in range(n))) for i, n in enumerate(images)]


def _load(file_id: FileId) -> ModelImage:
    return ModelImage(str(file_id), "image/png", PNG)


def test_only_the_newest_images_are_shown_again() -> None:
    turns = with_newest_images(_turns(2, 0, 2, 1), 2, _load)
    assert [len(t.images) for t in turns] == [0, 0, 1, 1]
    assert turns[2].images[0].id == str(turns[2].image_ids[-1])
    assert [len(t.images) for t in with_newest_images(_turns(2, 1), 0, _load)] == [0, 0]


def test_images_count_in_the_memory_budget_and_go_before_the_text() -> None:
    turns = with_newest_images(_turns(1, 1), 5, _load)
    kept = remembered(turns, None, IMAGE_TOKENS + 100, len)
    assert [(t.query, len(t.images)) for t in kept] == [("q0", 0), ("q1", 1)]


class Blind(ScriptedRunner):
    """A model that refuses every image."""

    def run(self, request: ModelRequest, sink) -> ModelResult:
        self.requests.append(request)
        if request.images or any(t.images for t in request.history):
            raise ChatModelError(ProviderErrorKind.INVALID_REQUEST)
        return ModelResult(usage=Usage(), completed=True)


def test_a_model_that_cannot_see_says_so() -> None:
    world, caller = World(runner=Blind()), visitor()
    image = world.images.upload(caller, Upload("a.png", PNG))

    started = world.ask(caller, "What is this?", [image])

    assert world.runs.runs[started.run_id].error_code == ChatErrorCode.IMAGES_REFUSED


def test_images_of_earlier_messages_never_block_a_conversation() -> None:
    world, caller = World(runner=Blind()), visitor()
    history = [Turn("What is this?", "A cat.", image_ids=(world.images.upload(caller, Upload("a.png", PNG)),))]
    world.runs.history = lambda *_, **__: history  # pyrefly: ignore[bad-assignment]

    started = world.ask(caller, "And now?")

    assert world.runs.runs[started.run_id].status is MessageStatus.SUCCEEDED
    assert [len(r.history[0].images) for r in world.runner.requests] == [1, 0]


def test_images_can_be_added_for_a_run_whatever_the_settings() -> None:
    world, caller = World(ImageSettings(enabled=False)), visitor()
    image = world.images.add(owner_of(caller), Upload("chart.png", PNG))
    assert world.images.load(caller.workspace_id, image) == ModelImage(str(image), "image/png", PNG)
    assert world.images.load(WorkspaceId(uuid4()), image) is None
