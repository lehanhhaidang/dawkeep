"""An agent's image settings, read from its row; shared by the slices that need them."""

from domain.images import ImageSettings
from models import App


def image_settings(app: App) -> ImageSettings:
    return ImageSettings(
        enabled=app.image_input,
        max_images=app.max_images,
        max_mb=app.max_image_mb,
        remembered=app.remembered_images,
    )
