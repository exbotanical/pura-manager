from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence
    from pathlib import PurePosixPath

    from music_manager_runtime.config import TomlTable


@dataclass(frozen=True, slots=True)
class SyncOutcome:
    """What a sync changed, as the player needs to hear of it."""

    files_changed: bool
    playlists_written: bool
    playlists_deleted: tuple[str, ...]


class Device(Protocol):
    """Every decision that depends on the player rather than on exFAT or beets."""

    model: ClassVar[str]
    display_name: ClassVar[str]
    # Settings the device supplies; a user config.toml overrides each of them.
    config_defaults: ClassVar[TomlTable]
    # The highest code point the player opens in a file name.
    highest_code_point: ClassVar[int]
    # Art modes that the player shows wrongly; art in them is converted.
    converted_art_modes: ClassVar[frozenset[str]]

    def render_playlist(self, paths: Iterable[PurePosixPath]) -> bytes:
        """Render card-root-relative paths as a playlist the player imports."""
        ...

    def card_genre(self, genres: Sequence[str]) -> str | None:
        """Return the genre tag that a copy carries, or None for no genre tag."""
        ...

    def unopenable_name(self, code_points: Sequence[str]) -> str:
        """Describe a name with ``code_points`` above ``highest_code_point``."""
        ...

    def instructions(self, outcome: SyncOutcome) -> list[str]:
        """Return what the user does on the player after a sync."""
        ...
