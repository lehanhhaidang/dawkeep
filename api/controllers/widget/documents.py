"""Files of chat messages for the agent to read (spec FI-01): upload one, then send its id with a message."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, UploadFile, status
from pydantic import BaseModel, Field

from controllers.body_limits import DOCUMENT_BODY_BYTES
from controllers.widget.session import WidgetCallerDep
from domain.documents import MAX_DOCUMENT_MB, MAX_DOCUMENTS_PER_MESSAGE
from extensions.application_services import ApplicationServices
from extensions.dependencies import ServicesDep
from libs.caller import ChatCaller
from services.chat.contracts import DocumentTooLargeError
from services.files.contracts import SUPPORTED_EXTENSIONS, FileId, Upload

router = APIRouter(prefix="/widget/api", tags=["chat"])

DocumentIds = Annotated[
    list[UUID],
    Field(max_length=MAX_DOCUMENTS_PER_MESSAGE, description="Files uploaded before, in order. Each is sent once."),
]


class DocumentSettingsResponse(BaseModel):
    enabled: bool
    max_documents: int
    max_mb: int
    extensions: list[str] = Field(description="The types of files that can be read, such as `pdf`.")


class UploadedDocumentResponse(BaseModel):
    id: UUID


def document_settings(services: ApplicationServices, caller: ChatCaller) -> DocumentSettingsResponse:
    settings = services.chat_documents.settings(caller)
    return DocumentSettingsResponse(
        enabled=settings.enabled,
        max_documents=settings.max_documents,
        max_mb=settings.max_mb,
        extensions=sorted(SUPPORTED_EXTENSIONS),
    )


def store_document(services: ApplicationServices, caller: ChatCaller, file: UploadFile) -> UploadedDocumentResponse:
    limit = MAX_DOCUMENT_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise DocumentTooLargeError(MAX_DOCUMENT_MB)
    return UploadedDocumentResponse(id=services.chat_documents.upload(caller, Upload(file.filename or "file", data)))


@router.get("/document-settings", response_model=DocumentSettingsResponse)
def get_document_settings(caller: WidgetCallerDep, services: ServicesDep) -> DocumentSettingsResponse:
    """Whether this chat takes files for the agent to read, how many, and which."""
    return document_settings(services, caller)


@router.post(
    "/documents",
    response_model=UploadedDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    max_body_size=DOCUMENT_BODY_BYTES,
)
def upload_chat_document(
    file: Annotated[UploadFile, File()], caller: WidgetCallerDep, services: ServicesDep
) -> UploadedDocumentResponse:
    """Upload one file with text. It is deleted after a day when no message uses it."""
    return store_document(services, caller, file)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard_chat_document(document_id: UUID, caller: WidgetCallerDep, services: ServicesDep) -> None:
    """Remove a file that was not sent yet."""
    services.chat_documents.discard(caller, FileId(document_id))
