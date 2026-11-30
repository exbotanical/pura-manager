import logging
from io import BytesIO
from typing import TYPE_CHECKING

from PIL import Image, UnidentifiedImageError

if TYPE_CHECKING:
    from pura_manager.config.model import TransformSettings

log = logging.getLogger(__name__)

JPEG_MIME = "image/jpeg"
KEPT_MODES = frozenset({"RGB", "L"})


def image_size(data: bytes) -> tuple[int, int] | None:
    try:
        with Image.open(BytesIO(data)) as image:
            return image.size
    except UnidentifiedImageError, OSError:
        return None


class ArtPolicy:
    """Converts art in the given modes to RGB and downscales art above a size."""

    def __init__(
        self, settings: TransformSettings, converted_modes: frozenset[str]
    ) -> None:
        self._max_px: int = settings.art_max_px
        self._quality: int = settings.art_jpeg_quality
        self._converted_modes: frozenset[str] = converted_modes

    def needs_conversion(self, data: bytes) -> bool:
        try:
            with Image.open(BytesIO(data)) as image:
                converted = image.mode in self._converted_modes
                return converted or max(image.size) > self._max_px
        except UnidentifiedImageError, OSError:
            log.warning("art of %d bytes is not an image Pillow reads; kept", len(data))
            return False

    def convert(self, data: bytes) -> bytes:
        """Return ``data`` as a baseline JPEG no larger than the maximum size."""
        with Image.open(BytesIO(data)) as source:
            image = source if source.mode in KEPT_MODES else source.convert("RGB")
            if max(image.size) > self._max_px:
                image.thumbnail((self._max_px, self._max_px), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(
                output,
                "JPEG",
                quality=self._quality,
                progressive=False,
                optimize=True,
            )
        return output.getvalue()
