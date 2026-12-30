"""Files an agent makes for the person it talks to (spec FI-01).

Invariants:
- A file belongs to the end user of the run it was made in, and only they can read it. What another agent makes as a
  tool belongs to the run the end user started.
- The file is stored and linked to its message in one step, so an answer never names a file that is not there.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from libs.caller import ChatCaller, WorkspaceId
from services.chat.contracts import ChatError, MadeFile, Owner, RunId, owner_of
from services.files.checks import extension_of
from services.files.contracts import FileId, FileKey, FileStore, StoredFile, StoredFileMissingError
from services.files.documents import DocumentFormat, DocumentWriter

MAX_NAME = 120


class MadeFileError(Exception):
    """`message` is for the model."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class MadeFileNotFoundError(ChatError):
    message = "This file does not exist."


class MadeFileStore(Protocol):
    def add(self, workspace_id: WorkspaceId, run_id: RunId, file: StoredFile) -> FileId | None:
        """Store the row and link it to the message of the run an end user started. None when there is no such run.
        Raises `StorageQuotaReachedError`."""
        ...

    def of_run(self, run_id: RunId) -> tuple[MadeFile, ...]:
        """In the order they were made."""
        ...

    def key(self, file_id: FileId) -> FileKey | None: ...

    def find(self, owner: Owner, file_id: FileId) -> tuple[MadeFile, FileKey] | None:
        """None when it is not one an agent made for `owner`."""
        ...


@dataclass(frozen=True, slots=True)
class MadeFileService:
    store: MadeFileStore
    files: FileStore
    writer: DocumentWriter
    new_id: Callable[[], UUID]
    max_bytes: Callable[[], int]

    def make(self, workspace_id: WorkspaceId, run_id: UUID, name: str, target: DocumentFormat, text: str) -> MadeFile:
        """Raises `MadeFileError`, `DocumentWriteError`, or `StorageQuotaReachedError`; nothing is stored then."""
        filename = file_name(name, target)
        data = self.writer.write(target, text)
        if len(data) > self.max_bytes():
            raise MadeFileError("The file is too large. Make a shorter one.")
        stored = StoredFile(
            key=FileKey(f"files/{workspace_id}/chat/{self.new_id()}.{target.value}"),
            workspace_id=workspace_id,
            filename=filename,
            extension=target.value,
            size_bytes=len(data),
            content_hash=hashlib.sha256(data).hexdigest(),
        )
        self.files.save(stored.key, data)
        file_id = None
        try:
            file_id = self.store.add(workspace_id, RunId(run_id), stored)
        finally:
            if file_id is None:
                self.files.delete(stored.key)
        if file_id is None:
            raise MadeFileError("Files can only be made in a chat.")
        return MadeFile(file_id, filename, len(data))

    def of_run(self, run_id: RunId) -> tuple[MadeFile, ...]:
        return self.store.of_run(run_id)

    def open(self, caller: ChatCaller, file_id: FileId) -> tuple[MadeFile, bytes]:
        """Raises `MadeFileNotFoundError`."""
        found = self.store.find(owner_of(caller), file_id)
        if found is None:
            raise MadeFileNotFoundError
        try:
            return found[0], self.files.load(found[1])
        except StoredFileMissingError as error:
            raise MadeFileNotFoundError from error

    def contents(self, run_id: RunId) -> list[tuple[str, bytes]]:
        """Name and bytes of each file of a run, for a channel or a workflow that hands them on."""
        found = []
        for file in self.store.of_run(run_id):
            key = self.store.key(file.id)
            if key is not None and self.files.exists(key):
                found.append((file.name, self.files.load(key)))
        return found


def file_name(name: str, target: DocumentFormat) -> str:
    """The name with the ending of its format. Raises `MadeFileError` for a path or an empty name."""
    shown = " ".join(name.split())
    if any(c in '/\\:*?"<>|' or not c.isprintable() for c in shown):
        raise MadeFileError('A file name cannot contain / \\ : * ? " < > |.')
    stem = shown[: -len(target.value) - 1] if extension_of(shown) == target.value else shown
    stem = stem[:MAX_NAME].strip(" .")
    if not stem:
        raise MadeFileError("Give the file a name.")
    return f"{stem}.{target.value}"
