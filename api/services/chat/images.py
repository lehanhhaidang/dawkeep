"""Images end users send with a message (spec VI-01).

Invariants:
- An image belongs to the end user who uploaded it, on one deployment. Nobody else can send or read it.
- Its format is known from its bytes; the name is kept for display only.
- An image no message uses is deleted a day after it was uploaded, also when its message was deleted later.
"""

import hashlib
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from domain.images import EXTENSIONS, ImageSettings, media_type_of
from libs.caller import ChatCaller, WorkspaceId
from services.chat.contracts import (
    ImageNotFoundError,
    ImagesNotAllowedError,
    ImageStorageFullError,
    ImageTooLargeError,
    ImageTypeNotAllowedError,
    ModelImage,
    Owner,
    TooManyImagesError,
    owner_of,
)
from services.files.contracts import FileId, FileKey, FileStore, StoredFile, StoredFileMissingError, Upload
from services.quotas.contracts import StorageQuotaReachedError

logger = logging.getLogger(__name__)

BYTES_PER_MB = 1024 * 1024
MAX_UNSENT = 20
"""Images one end user may have uploaded without sending them."""
KEEP_UNSENT = timedelta(days=1)
MAX_NAME = 255


class ChatImageStore(Protocol):
    """Rows of chat images. Another owner's images behave as missing."""

    def settings(self, owner: Owner) -> ImageSettings:
        """The agent's settings; turned off when the agent is gone."""
        ...

    def add(self, owner: Owner, file: StoredFile) -> FileId:
        """Raises `StorageQuotaReachedError`."""
        ...

    def unsent(self, owner: Owner) -> set[FileId]:
        """The owner's images that no message uses."""
        ...

    def key(self, owner: Owner, file_id: FileId) -> FileKey | None: ...

    def key_in_workspace(self, workspace_id: WorkspaceId, file_id: FileId) -> FileKey | None:
        """For a worker, which has the id from the message itself."""
        ...

    def remove_unsent(self, owner: Owner, file_id: FileId) -> FileKey | None:
        """Delete the row; None when there is none or a message uses it."""
        ...

    def remove_unused(self, before: datetime) -> list[FileKey]:
        """Delete the rows of images uploaded before `before` that no message uses."""
        ...


@dataclass(frozen=True, slots=True)
class ChatImageService:
    store: ChatImageStore
    files: FileStore
    clock: Callable[[], datetime]
    new_id: Callable[[], UUID]

    def settings(self, caller: ChatCaller) -> ImageSettings:
        return self.store.settings(owner_of(caller))

    def upload(self, caller: ChatCaller, upload: Upload) -> FileId:
        """Raises `ImagesNotAllowedError`, `ImageTooLargeError`, `ImageTypeNotAllowedError`, `TooManyImagesError`,
        or `ImageStorageFullError`; nothing is stored then."""
        owner = owner_of(caller)
        settings = self.store.settings(owner)
        if not settings.enabled:
            raise ImagesNotAllowedError
        if len(upload.data) > settings.max_mb * BYTES_PER_MB:
            raise ImageTooLargeError(settings.max_mb)
        if len(self.store.unsent(owner)) >= MAX_UNSENT:
            raise TooManyImagesError(MAX_UNSENT)
        return self.add(owner, upload)

    def add(self, owner: Owner, upload: Upload) -> FileId:
        """Store an image for a message of `owner`, whatever the agent's settings say: for images an admin's
        workflow sends. Raises `ImageTypeNotAllowedError` or `ImageStorageFullError`."""
        media_type = media_type_of(upload.data)
        if media_type is None:
            raise ImageTypeNotAllowedError
        extension = EXTENSIONS[media_type]
        stored = StoredFile(
            key=FileKey(f"files/{owner.workspace_id}/chat/{self.new_id()}.{extension}"),
            workspace_id=owner.workspace_id,
            filename=upload.filename[:MAX_NAME],
            extension=extension,
            size_bytes=len(upload.data),
            content_hash=hashlib.sha256(upload.data).hexdigest(),
        )
        self.files.save(stored.key, upload.data)
        recorded = False
        try:
            file_id = self.store.add(owner, stored)
            recorded = True
        except StorageQuotaReachedError as error:
            raise ImageStorageFullError from error
        finally:
            if not recorded:
                self.files.delete(stored.key)
        return file_id

    def check(self, caller: ChatCaller, file_ids: Sequence[FileId]) -> None:
        """Whether `caller` may send these with one message. Raises `ImagesNotAllowedError`, `TooManyImagesError`,
        or `ImageNotFoundError`."""
        if not file_ids:
            return
        owner = owner_of(caller)
        settings = self.store.settings(owner)
        if not settings.enabled:
            raise ImagesNotAllowedError
        if len(file_ids) > settings.max_images:
            raise TooManyImagesError(settings.max_images)
        if len(set(file_ids)) != len(file_ids) or not self.store.unsent(owner).issuperset(file_ids):
            raise ImageNotFoundError

    def open(self, caller: ChatCaller, file_id: FileId) -> ModelImage:
        """An image the caller uploaded. Raises `ImageNotFoundError`."""
        image = self._read(file_id, self.store.key(owner_of(caller), file_id))
        if image is None:
            raise ImageNotFoundError
        return image

    def discard(self, caller: ChatCaller, file_id: FileId) -> None:
        """Remove an image before it is sent. Raises `ImageNotFoundError`."""
        key = self.store.remove_unsent(owner_of(caller), file_id)
        if key is None:
            raise ImageNotFoundError
        self.files.delete(key)

    def load(self, workspace_id: WorkspaceId, file_id: FileId) -> ModelImage | None:
        """An image of a message, for the model; None when it is gone."""
        return self._read(file_id, self.store.key_in_workspace(workspace_id, file_id))

    def purge(self) -> int:
        """Rows go first: bytes left behind by a failure waste space, a row without bytes would break a message."""
        keys = self.store.remove_unused(self.clock() - KEEP_UNSENT)
        for key in keys:
            self.files.delete(key)
        return len(keys)

    def _read(self, file_id: FileId, key: FileKey | None) -> ModelImage | None:
        if key is None:
            return None
        try:
            data = self.files.load(key)
        except StoredFileMissingError:
            logger.warning("chat image %s has no stored bytes", file_id)
            return None
        media_type = media_type_of(data)
        return ModelImage(id=str(file_id), media_type=media_type, data=data) if media_type else None
