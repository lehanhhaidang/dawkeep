"""Images of chat messages (spec VI-01): upload one, then send its id with a message."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, File, Response, UploadFile, status
from pydantic import BaseModel, Field

from controllers.body_limits import IMAGE_BODY_BYTES
from controllers.widget.session import WidgetCallerDep
from domain.images import EXTENSIONS, MAX_IMAGE_MB, MAX_IMAGES_PER_MESSAGE
from extensions.application_services import ApplicationServices
from extensions.dependencies import ServicesDep
from libs.caller import ChatCaller
from services.chat.contracts import ImageTooLargeError
from services.files.contracts import FileId, Upload

router = APIRouter(prefix="/widget/api", tags=["chat"])

IMAGE_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_200_OK: {
        "description": "The image.",
        "content": {media_type: {"schema": {"type": "string", "format": "binary"}} for media_type in EXTENSIONS},
    }
}
ImageIds = Annotated[
    list[UUID],
    Field(max_length=MAX_IMAGES_PER_MESSAGE, description="Images uploaded before, in order. Each is sent once."),
]


class ImageSettingsResponse(BaseModel):
    enabled: bool
    max_images: int
    max_mb: int


class UploadedImageResponse(BaseModel):
    id: UUID


def image_settings(services: ApplicationServices, caller: ChatCaller) -> ImageSettingsResponse:
    settings = services.chat_images.settings(caller)
    return ImageSettingsResponse(enabled=settings.enabled, max_images=settings.max_images, max_mb=settings.max_mb)


def store_image(services: ApplicationServices, caller: ChatCaller, file: UploadFile) -> UploadedImageResponse:
    limit = MAX_IMAGE_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise ImageTooLargeError(MAX_IMAGE_MB)
    return UploadedImageResponse(id=services.chat_images.upload(caller, Upload(file.filename or "image", data)))


def image_bytes(services: ApplicationServices, caller: ChatCaller, image_id: UUID) -> Response:
    """The type comes from the bytes, and `nosniff` keeps a browser from reading them as anything else."""
    image = services.chat_images.open(caller, FileId(image_id))
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"}
    return Response(image.data, media_type=image.media_type, headers=headers)


@router.get("/image-settings", response_model=ImageSettingsResponse)
def get_image_settings(caller: WidgetCallerDep, services: ServicesDep) -> ImageSettingsResponse:
    """Whether this chat takes images, and how many."""
    return image_settings(services, caller)


@router.post(
    "/images",
    response_model=UploadedImageResponse,
    status_code=status.HTTP_201_CREATED,
    max_body_size=IMAGE_BODY_BYTES,
)
def upload_chat_image(
    file: Annotated[UploadFile, File()], caller: WidgetCallerDep, services: ServicesDep
) -> UploadedImageResponse:
    """Upload one image (JPEG, PNG, GIF, or WebP). It is deleted after a day when no message uses it."""
    return store_image(services, caller, file)


@router.get("/images/{image_id}", response_class=Response, responses=IMAGE_RESPONSE)
def get_chat_image(image_id: UUID, caller: WidgetCallerDep, services: ServicesDep) -> Response:
    """An image the caller uploaded."""
    return image_bytes(services, caller, image_id)


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard_chat_image(image_id: UUID, caller: WidgetCallerDep, services: ServicesDep) -> None:
    """Remove an image that was not sent yet."""
    services.chat_images.discard(caller, FileId(image_id))
