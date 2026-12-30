"""SQL implementation of `MadeFileStore`: an attachment of the message, marked as made by the agent."""

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, sessionmaker

from libs.caller import WorkspaceId
from models import ChatFile, Message, MessageAttachment, UploadedFile
from repositories.quotas.quota_repository import require_room
from services.chat.contracts import MadeFile, Owner, RunId
from services.files.contracts import FileId, FileKey, StoredFile

MAX_CHAIN = 20


class SqlMadeFileStore:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def add(self, workspace_id: WorkspaceId, run_id: RunId, file: StoredFile) -> FileId | None:
        with self._sessions.begin() as session:
            message = _started_by_a_person(session, workspace_id, run_id)
            if message is None:
                return None
            require_room(session, workspace_id, storage_bytes=file.size_bytes)
            row = UploadedFile(
                workspace_id=workspace_id,
                storage_key=file.key,
                name=file.filename,
                extension=file.extension,
                size_bytes=file.size_bytes,
                content_hash=file.content_hash,
            )
            session.add(row)
            session.flush()
            last = session.scalar(
                select(func.max(MessageAttachment.position)).where(MessageAttachment.message_id == message.id)
            )
            session.add_all(
                [
                    ChatFile(
                        workspace_id=workspace_id,
                        file_id=row.id,
                        app_id=message.app_id,
                        deployment_id=message.deployment_id,
                        end_user_id=message.end_user_id,
                    ),
                    MessageAttachment(
                        workspace_id=workspace_id,
                        app_id=message.app_id,
                        message_id=message.id,
                        file_id=row.id,
                        position=0 if last is None else last + 1,
                        made_by_agent=True,
                    ),
                ]
            )
            return FileId(row.id)

    def of_run(self, run_id: RunId) -> tuple[MadeFile, ...]:
        statement = _made().where(MessageAttachment.message_id == run_id).order_by(MessageAttachment.position)
        with self._sessions() as session:
            return tuple(MadeFile(FileId(row.id), row.name, row.size_bytes) for row in session.scalars(statement))

    def key(self, file_id: FileId) -> FileKey | None:
        with self._sessions() as session:
            row = session.scalar(_made().where(UploadedFile.id == file_id))
            return FileKey(row.storage_key) if row is not None else None

    def find(self, owner: Owner, file_id: FileId) -> tuple[MadeFile, FileKey] | None:
        statement = (
            _made()
            .join(ChatFile, ChatFile.file_id == UploadedFile.id)
            .where(
                UploadedFile.id == file_id,
                ChatFile.workspace_id == owner.workspace_id,
                ChatFile.app_id == owner.app_id,
                ChatFile.deployment_id == owner.deployment_id,
                ChatFile.end_user_id == owner.end_user_id,
            )
        )
        with self._sessions() as session:
            row = session.scalar(statement)
            if row is None:
                return None
            return MadeFile(FileId(row.id), row.name, row.size_bytes), FileKey(row.storage_key)


def _made() -> Select[Any]:
    return (
        select(UploadedFile)
        .join(MessageAttachment, MessageAttachment.file_id == UploadedFile.id)
        .where(MessageAttachment.made_by_agent)
    )


def _started_by_a_person(session: Session, workspace_id: WorkspaceId, run_id: RunId) -> Message | None:
    """The message at the top of a chain of agents, locked, so two files made at once get different positions."""
    wanted = run_id
    for _ in range(MAX_CHAIN):
        parent = session.scalar(
            select(Message.parent_run_id).where(Message.workspace_id == workspace_id, Message.id == wanted)
        )
        if parent is None:
            break
        wanted = RunId(parent)
    statement = select(Message).where(Message.workspace_id == workspace_id, Message.id == wanted)
    return session.scalar(statement.with_for_update())
