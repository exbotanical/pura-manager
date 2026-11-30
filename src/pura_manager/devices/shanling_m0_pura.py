from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence
    from pathlib import PurePosixPath

    from music_manager_runtime.config import TomlTable

    from pura_manager.devices.device import SyncOutcome

# The player's own playlist export format: the card root is drive A:,
# separators are backslashes, lines end in CRLF, and there is no BOM or header.
DRIVE = "A:\\"
SEPARATOR = "\\"
LINE_END = "\r\n"
QUARTER_NOTE = "\u2669"
UPDATE_REMINDER = "run System → Update Music on the player"
IMPORT_REMINDER = (
    "then My Music → Playlists → ⋮ → Import (import replaces same-named playlists)"
)


class ShanlingM0Pura:
    """The Shanling M0 Pura, firmware V1.1."""

    model: ClassVar[str] = "shanling-m0-pura"
    display_name: ClassVar[str] = "Shanling M0 Pura"
    config_defaults: ClassVar[TomlTable] = {
        # The player imports playlists from this folder and exports to it.
        "card": {"playlist_dir": "_explaylist_data", "managed_file_warning": 20000},
        "transform": {"art_max_px": 1000},
        # The player cannot open a name with a character above U+FFFF, so the
        # musical quarter note, decomposed and composed, becomes U+2669.
        "names": {
            "replace": {
                "\U0001d158\U0001d165": QUARTER_NOTE,
                "\U0001d15f": QUARTER_NOTE,
            }
        },
    }
    highest_code_point: ClassVar[int] = 0xFFFF
    converted_art_modes: ClassVar[frozenset[str]] = frozenset({"CMYK"})

    def render_playlist(self, paths: Iterable[PurePosixPath]) -> bytes:
        lines = (DRIVE + SEPARATOR.join(path.parts) + LINE_END for path in paths)
        return "".join(lines).encode("utf-8")

    def card_genre(self, genres: Sequence[str]) -> str | None:
        # The player files a track under one exact tag string and splits none.
        return genres[0] if genres else None

    def unopenable_name(self, code_points: Sequence[str]) -> str:
        return (
            f"the player cannot open names with {', '.join(code_points)};"
            " add a [names].replace entry for it"
        )

    def instructions(self, outcome: SyncOutcome) -> list[str]:
        lines: list[str] = []
        if outcome.files_changed:
            lines.append(UPDATE_REMINDER)
        if outcome.playlists_written:
            lines.append(IMPORT_REMINDER)
        # The player keeps imported playlists itself.
        lines.extend(
            f"delete playlist {name} on the player"
            for name in outcome.playlists_deleted
        )
        return lines
