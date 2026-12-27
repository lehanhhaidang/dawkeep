"""SQL implementation of `SnapshotSource`: how agents and knowledge bases are set up right now (spec EV-01, 3.6)."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from enums.knowledge import DocumentStatus
from enums.tool_policy import ToolMode
from libs.caller import WorkspaceId
from models import App, AppKnowledgeBase, AppRetrievalSettings, AppToolAttachment, Document, KnowledgeBase
from services.ingestion.indexing import SPLITTER_VERSION


class SqlSnapshotSource:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def agent(self, workspace_id: WorkspaceId, app_id: UUID) -> Mapping[str, Any]:
        with self._sessions() as session:
            app = session.scalar(select(App).where(App.workspace_id == workspace_id, App.id == app_id))
            if app is None:
                return {}
            settings = session.scalar(
                select(AppRetrievalSettings.settings).where(
                    AppRetrievalSettings.workspace_id == workspace_id, AppRetrievalSettings.app_id == app_id
                )
            )
            links = session.execute(
                select(AppKnowledgeBase.knowledge_base_id, AppKnowledgeBase.filters).where(
                    AppKnowledgeBase.workspace_id == workspace_id, AppKnowledgeBase.app_id == app_id
                )
            ).all()
            tools = session.execute(
                select(AppToolAttachment.tool, AppToolAttachment.mode)
                .where(
                    AppToolAttachment.workspace_id == workspace_id,
                    AppToolAttachment.app_id == app_id,
                    AppToolAttachment.enabled.is_(True),
                )
                .order_by(AppToolAttachment.tool)
            ).all()
            filters = {str(kb_id): conditions for kb_id, conditions in links if conditions}
            return {
                "id": str(app.id),
                "name": app.name,
                "prompt_version": app.published_version,
                "provider": app.model_provider,
                "model": app.model_name,
                "retrieval": settings or {},
                "filters": filters,
                "tools": [tool for tool, _ in tools],
                "approval_tools": [tool for tool, mode in tools if mode is ToolMode.APPROVAL],
                "knowledge_bases": _bases(session, workspace_id, [kb_id for kb_id, _ in links]),
            }

    def knowledge_bases(self, workspace_id: WorkspaceId, ids: Sequence[UUID]) -> list[Mapping[str, Any]]:
        with self._sessions() as session:
            return _bases(session, workspace_id, ids)


def _bases(session: Session, workspace_id: WorkspaceId, ids: Sequence[UUID]) -> list[Mapping[str, Any]]:
    if not ids:
        return []
    ready = dict(
        session.execute(
            select(Document.knowledge_base_id, func.count())
            .where(
                Document.workspace_id == workspace_id,
                Document.knowledge_base_id.in_(ids),
                Document.status == DocumentStatus.READY,
            )
            .group_by(Document.knowledge_base_id)
        )
        .tuples()
        .all()
    )
    found = session.scalars(
        select(KnowledgeBase)
        .where(KnowledgeBase.workspace_id == workspace_id, KnowledgeBase.id.in_(ids))
        .order_by(KnowledgeBase.name)
    )
    return [
        {
            "id": str(base.id),
            "name": base.name,
            "chunk_mode": base.chunk_mode.value,
            "chunk_settings": dict(base.chunk_settings),
            "splitter_version": SPLITTER_VERSION,
            "embedding_provider": base.embedding_provider,
            "embedding_model": base.embedding_model,
            "external": base.external_api_id is not None,
            "ready_documents": ready.get(base.id, 0),
        }
        for base in found
    ]
