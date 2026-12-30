"""SQL implementation of `ChatImageStore` and `ChatDocumentStore`. What people send is a file with an owner
(`chat_files`); one with text is for the agent to read, any other is an image."""

from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, delete, exists, select
from sqlalchemy.orm import Session, sessionmaker

from domain.documents import DocumentSettings
from domain.images import ImageSettings
from libs.caller import WorkspaceId
from models import App, ChatFile, MessageAttachment, UploadedFile
from repositories.apps.image_settings import document_settings, image_settings
from repositories.files.file_rows import delete_file_rows
from repositories.quotas.quota_repository import require_room
from services.chat.contracts import ImageNotFoundError, Owner
from services.files.contracts import FileId, FileKey, StoredFile

PURGE_BATCH = 500


def _mine(owner: Owner) -> list[ColumnElement[bool]]:
    return [
        ChatFile.workspace_id == owner.workspace_id,
        ChatFile.app_id == owner.app_id,
        ChatFile.deployment_id == owner.deployment_id,
        ChatFile.end_user_id == owner.end_user_id,
    ]


def _unused() -> ColumnElement[bool]:
    return ~exists().where(MessageAttachment.file_id == ChatFile.file_id)


def claim_images(session: Session, owner: Owner, file_ids: tuple[FileId, ...]) -> None:
    """Lock the images a new message will use, so the clean-up leaves them. Raises `ImageNotFoundError` unless all
    are the owner's and no message uses them."""
    statement = select(ChatFile.file_id).where(*_mine(owner), ChatFile.file_id.in_(file_ids), _unused())
    if set(session.scalars(statement.with_for_update(of=ChatFile))) != set(file_ids):
        raise ImageNotFoundError


class SqlChatImageStore:
    kind: ColumnElement[bool] = ChatFile.text.is_(None)
    """The rows this store sees."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def settings(self, owner: Owner) -> ImageSettings:
        with self._sessions() as session:
            app = session.scalar(select(App).where(App.workspace_id == owner.workspace_id, App.id == owner.app_id))
            return image_settings(app) if app is not None else ImageSettings()

    def add(self, owner: Owner, file: StoredFile, text: str | None = None) -> FileId:
        with self._sessions.begin() as session:
            require_room(session, owner.workspace_id, storage_bytes=file.size_bytes)
            row = UploadedFile(
                workspace_id=owner.workspace_id,
                storage_key=file.key,
                name=file.filename,
                extension=file.extension,
                size_bytes=file.size_bytes,
                content_hash=file.content_hash,
            )
            session.add(row)
            session.flush()
            session.add(
                ChatFile(
                    workspace_id=owner.workspace_id,
                    file_id=row.id,
                    app_id=owner.app_id,
                    deployment_id=owner.deployment_id,
                    end_user_id=owner.end_user_id,
                    text=text,
                )
            )
            return FileId(row.id)

    def unsent(self, owner: Owner) -> set[FileId]:
        with self._sessions() as session:
            return {
                FileId(f) for f in session.scalars(select(ChatFile.file_id).where(*_mine(owner), self.kind, _unused()))
            }

    def key(self, owner: Owner, file_id: FileId) -> FileKey | None:
        return self._key(*_mine(owner), self.kind, ChatFile.file_id == file_id)

    def key_in_workspace(self, workspace_id: WorkspaceId, file_id: FileId) -> FileKey | None:
        return self._key(ChatFile.workspace_id == workspace_id, ChatFile.file_id == file_id)

    def _key(self, *where: Any) -> FileKey | None:
        statement = select(UploadedFile.storage_key).join(ChatFile, ChatFile.file_id == UploadedFile.id).where(*where)
        with self._sessions() as session:
            found = session.scalar(statement)
            return FileKey(found) if found is not None else None

    def remove_unsent(self, owner: Owner, file_id: FileId) -> FileKey | None:
        with self._sessions.begin() as session:
            statement = select(ChatFile.id).where(*_mine(owner), self.kind, ChatFile.file_id == file_id, _unused())
            if session.scalar(statement.with_for_update(of=ChatFile)) is None:
                return None
            return next(iter(delete_file_rows(session, owner.workspace_id, [file_id])), None)

    def remove_unused(self, before: datetime) -> list[FileKey]:
        """At most `PURGE_BATCH` at a time. A message that takes an image meanwhile holds its row, which is skipped."""
        statement = (
            select(ChatFile.file_id)
            .where(ChatFile.created_at < before, _unused())
            .limit(PURGE_BATCH)
            .with_for_update(of=ChatFile, skip_locked=True)
        )
        with self._sessions.begin() as session:
            unused = list(session.scalars(statement))
            if not unused:
                return []
            keys = session.scalars(select(UploadedFile.storage_key).where(UploadedFile.id.in_(unused)))
            found = [FileKey(key) for key in keys]
            session.execute(delete(UploadedFile).where(UploadedFile.id.in_(unused)))
            return found


class SqlChatDocumentStore(SqlChatImageStore):
    kind: ColumnElement[bool] = ChatFile.text.is_not(None)

    def document_settings(self, owner: Owner) -> DocumentSettings:
        with self._sessions() as session:
            app = session.scalar(select(App).where(App.workspace_id == owner.workspace_id, App.id == owner.app_id))
            return document_settings(app) if app is not None else DocumentSettings()
