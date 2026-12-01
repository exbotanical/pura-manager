from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from pura_manager.exfat.names import map_component

if TYPE_CHECKING:
    from pathlib import Path

    from pura_manager.config.model import Settings


def card_path(item_path: Path, settings: Settings) -> PurePosixPath | None:
    """Return where the card holds ``item_path``, or None outside the library.

    The card path is the library-relative path under the card's music root,
    with ``[names].replace`` applied to each component.
    """
    directory = settings.library.directory
    if not item_path.is_relative_to(directory):
        return None
    parts = item_path.relative_to(directory).parts
    return card_components(settings, settings.card.music_root, *parts)


def card_components(settings: Settings, *parts: str) -> PurePosixPath:
    """Join ``parts`` into a card path, mapping each component's name."""
    replace = settings.names.replace
    joined = PurePosixPath(*parts)
    return PurePosixPath(*(map_component(part, replace) for part in joined.parts))
