"""What an agent takes with a message, read from its row; shared by the slices that need it."""

from domain.documents import DocumentSettings
from domain.images import ImageSettings
from models import App


def image_settings(app: App) -> ImageSettings:
    return ImageSettings(
        enabled=app.image_input,
        max_images=app.max_images,
        max_mb=app.max_image_mb,
        remembered=app.remembered_images,
    )


def document_settings(app: App) -> DocumentSettings:
    return DocumentSettings(enabled=app.document_input, max_documents=app.max_documents, max_mb=app.max_document_mb)
