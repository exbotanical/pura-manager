import hashlib
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pura_manager.config.model import TransformSettings

# Raise when a code change alters the bytes a transform writes.
TRANSFORM_REVISION = 1
DIGEST_CHARACTERS = 12


def transform_version(settings: TransformSettings) -> str:
    """Return the version that a copy records, so a change rewrites every copy."""
    options = {
        "art_max_px": settings.art_max_px,
        "art_jpeg_quality": settings.art_jpeg_quality,
    }
    digest = hashlib.sha256(json.dumps(options, sort_keys=True).encode()).hexdigest()
    return f"{TRANSFORM_REVISION}:{digest[:DIGEST_CHARACTERS]}"
