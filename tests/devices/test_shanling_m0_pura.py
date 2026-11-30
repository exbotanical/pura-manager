from pathlib import PurePosixPath

import pytest

from pura_manager.devices.device import SyncOutcome
from pura_manager.devices.shanling_m0_pura import (
    IMPORT_REMINDER,
    UPDATE_REMINDER,
    ShanlingM0Pura,
)

DEVICE = ShanlingM0Pura()


def test_player_format() -> None:
    path = PurePosixPath("Music/Lucrecia Dalt/Anticlines (2018)/10 Helio Tanz.flac")
    data = DEVICE.render_playlist([path])
    assert (data, data.startswith(b"\xef\xbb\xbf")) == (
        b"A:\\Music\\Lucrecia Dalt\\Anticlines (2018)\\10 Helio Tanz.flac\r\n",
        False,
    )


def test_lines_keep_their_order() -> None:
    paths = [PurePosixPath("Music/b.mp3"), PurePosixPath("Music/a.mp3")]
    assert DEVICE.render_playlist(paths) == b"A:\\Music\\b.mp3\r\nA:\\Music\\a.mp3\r\n"


@pytest.mark.parametrize(
    ("genres", "expected"),
    [(("Jungle", "Drum & Bass"), "Jungle"), (("Drone",), "Drone"), ((), None)],
)
def test_card_genre(genres: tuple[str, ...], expected: str | None) -> None:
    assert DEVICE.card_genre(genres) == expected


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        (
            SyncOutcome(
                files_changed=True, playlists_written=False, playlists_deleted=()
            ),
            [UPDATE_REMINDER],
        ),
        (
            SyncOutcome(
                files_changed=True, playlists_written=True, playlists_deleted=("Old",)
            ),
            [UPDATE_REMINDER, IMPORT_REMINDER, "delete playlist Old on the player"],
        ),
        (
            SyncOutcome(
                files_changed=False, playlists_written=False, playlists_deleted=()
            ),
            [],
        ),
    ],
    ids=["audio-only", "playlists", "no-change"],
)
def test_instructions(outcome: SyncOutcome, expected: list[str]) -> None:
    assert DEVICE.instructions(outcome) == expected
