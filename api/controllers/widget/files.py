"""Files an agent made for an answer (spec FI-01)."""

from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Response, status

from controllers.widget.session import WidgetCallerDep
from extensions.application_services import ApplicationServices
from extensions.dependencies import ServicesDep
from libs.caller import ChatCaller
from services.files.contracts import FileId

router = APIRouter(prefix="/widget/api", tags=["chat"])

FILE_TYPE = "application/octet-stream"
FILE_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_200_OK: {
        "description": "The file.",
        "content": {FILE_TYPE: {"schema": {"type": "string", "format": "binary"}}},
    }
}


def file_bytes(services: ApplicationServices, caller: ChatCaller, file_id: UUID) -> Response:
    """Always a download of plain bytes: an HTML file must never run on this address."""
    file, data = services.made_files.open(caller, FileId(file_id))
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file.name, safe='')}",
    }
    return Response(data, media_type=FILE_TYPE, headers=headers)


@router.get("/files/{file_id}", response_class=Response, responses=FILE_RESPONSE)
def get_chat_file(file_id: UUID, caller: WidgetCallerDep, services: ServicesDep) -> Response:
    """A file the agent made for the caller."""
    return file_bytes(services, caller, file_id)
