"""Files end users send with a message for the agent to read (spec FI-01).

Invariants:
- A file belongs to the end user who uploaded it, on one deployment. Nobody else can send it.
- Its text is read once, at the upload, so a file nobody can read is refused before the question is asked, and later
  turns read the stored text.
- A file no message uses is deleted with the unused images (`services/chat/images.py`).
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from domain.documents import DocumentSettings
from domain.prompts.tool_results import cut
from libs.caller import ChatCaller
from services.chat.contracts import (
    DocumentHasNoTextError,
    DocumentNotFoundError,
    DocumentsNotAllowedError,
    DocumentStorageFullError,
    DocumentTooLargeError,
    DocumentTypeNotAllowedError,
    DocumentUnreadableError,
    Owner,
    TooManyDocumentsError,
    owner_of,
)
from services.files.checks import check_upload
from services.files.contracts import (
    SUPPORTED_EXTENSIONS,
    FileId,
    FileKey,
    FilesError,
    FileStore,
    FileTooLargeError,
    FileTypeNotAllowedError,
    StoredFile,
    Upload,
    UploadLimits,
)
from services.ingestion.contracts import DocumentReader, ReadError, ReadFailure
from services.quotas.contracts import StorageQuotaReachedError

BYTES_PER_MB = 1024 * 1024
MAX_UNSENT = 20
"""Files one end user may have uploaded without sending them."""
MAX_NAME = 255
NO_TEXT = frozenset({ReadFailure.NO_TEXT, ReadFailure.NO_TEXT_LAYER})


class ChatDocumentStore(Protocol):
    """Rows of files sent in chats. Another owner's files behave as missing."""

    def document_settings(self, owner: Owner) -> DocumentSettings:
        """The agent's settings; turned off when the agent is gone."""
        ...

    def add(self, owner: Owner, file: StoredFile, text: str | None = None) -> FileId:
        """Raises `StorageQuotaReachedError`."""
        ...

    def unsent(self, owner: Owner) -> set[FileId]: ...

    def remove_unsent(self, owner: Owner, file_id: FileId) -> FileKey | None:
        """Delete the row; None when there is none or a message uses it."""
        ...


@dataclass(frozen=True, slots=True)
class ChatDocumentService:
    store: ChatDocumentStore
    files: FileStore
    reader: DocumentReader
    new_id: Callable[[], UUID]
    max_chars: int
    """Of one file's text; the model is told when it was cut."""

    def settings(self, caller: ChatCaller) -> DocumentSettings:
        return self.store.document_settings(owner_of(caller))

    def upload(self, caller: ChatCaller, upload: Upload) -> FileId:
        """Raises a `ChatError` of a document; nothing is stored then."""
        owner = owner_of(caller)
        settings = self.store.document_settings(owner)
        if not settings.enabled:
            raise DocumentsNotAllowedError
        if len(self.store.unsent(owner)) >= MAX_UNSENT:
            raise TooManyDocumentsError(MAX_UNSENT)
        extension = _checked(upload, settings.max_mb)
        text = cut(self._text(extension, upload.data), self.max_chars)
        stored = StoredFile(
            key=FileKey(f"files/{owner.workspace_id}/chat/{self.new_id()}.{extension}"),
            workspace_id=owner.workspace_id,
            filename=upload.filename[:MAX_NAME],
            extension=extension,
            size_bytes=len(upload.data),
            content_hash=hashlib.sha256(upload.data).hexdigest(),
        )
        self.files.save(stored.key, upload.data)
        file_id = None
        try:
            file_id = self.store.add(owner, stored, text)
        except StorageQuotaReachedError as error:
            raise DocumentStorageFullError from error
        finally:
            if file_id is None:
                self.files.delete(stored.key)
        return file_id

    def check(self, caller: ChatCaller, file_ids: tuple[FileId, ...]) -> None:
        """Whether `caller` may send these with one message. Raises `DocumentsNotAllowedError`,
        `TooManyDocumentsError`, or `DocumentNotFoundError`."""
        owner = owner_of(caller)
        settings = self.store.document_settings(owner)
        if not settings.enabled:
            raise DocumentsNotAllowedError
        if len(file_ids) > settings.max_documents:
            raise TooManyDocumentsError(settings.max_documents)
        if len(set(file_ids)) != len(file_ids) or not self.store.unsent(owner).issuperset(file_ids):
            raise DocumentNotFoundError

    def discard(self, caller: ChatCaller, file_id: FileId) -> None:
        """Remove a file before it is sent. Raises `DocumentNotFoundError`."""
        key = self.store.remove_unsent(owner_of(caller), file_id)
        if key is None:
            raise DocumentNotFoundError
        self.files.delete(key)

    def _text(self, extension: str, data: bytes) -> str:
        try:
            read = self.reader.read(extension, data)
        except ReadError as error:
            if error.failure in NO_TEXT:
                raise DocumentHasNoTextError from error
            raise DocumentUnreadableError from error
        # PostgreSQL refuses the zero character, which some PDFs have.
        return "\n\n".join(section.text for section in read.sections).replace("\x00", "")


def _checked(upload: Upload, max_mb: int) -> str:
    """The extension of a file that is what its name says."""
    try:
        return check_upload(upload.filename, upload.data, UploadLimits(max_mb * BYTES_PER_MB, SUPPORTED_EXTENSIONS))
    except FileTooLargeError as error:
        raise DocumentTooLargeError(max_mb) from error
    except FileTypeNotAllowedError as error:
        raise DocumentTypeNotAllowedError from error
    except FilesError as error:
        raise DocumentUnreadableError from error
