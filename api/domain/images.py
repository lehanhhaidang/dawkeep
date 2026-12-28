"""Images a model may look at: which formats, and an agent's limits for them (spec VI-01)."""

from dataclasses import dataclass

EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
"""The formats every supported provider reads, with the extension a stored file gets."""

MIN_IMAGE_MB, MAX_IMAGE_MB = 1, 20
MAX_IMAGES_PER_MESSAGE = 10
MAX_REMEMBERED_IMAGES = 20


@dataclass(frozen=True, slots=True)
class ImageSettings:
    """What an admin allows for one agent. The defaults are suggestions."""

    enabled: bool = False
    max_images: int = 3
    """Per message."""
    max_mb: int = 10
    """Per image."""
    remembered: int = 4
    """The newest images of earlier messages the model sees again; 0 for none."""

    def is_valid(self) -> bool:
        return (
            1 <= self.max_images <= MAX_IMAGES_PER_MESSAGE
            and MIN_IMAGE_MB <= self.max_mb <= MAX_IMAGE_MB
            and 0 <= self.remembered <= MAX_REMEMBERED_IMAGES
        )


def media_type_of(data: bytes) -> str | None:
    """The image format by content, whatever the file is called; None when it is not one of `EXTENSIONS`."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None
