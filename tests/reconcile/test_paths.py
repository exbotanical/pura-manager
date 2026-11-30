from pathlib import Path, PurePosixPath

import pytest

from pura_manager.reconcile.paths import card_path
from tests.fakes import MUSIC, make_settings


@pytest.mark.parametrize(
    ("item_path", "expected"),
    [
        (
            MUSIC / "music_archive/Steve Reich/Drumming (1971)/01 Part I.flac",
            PurePosixPath("Music/Steve Reich/Drumming (1971)/01 Part I.flac"),
        ),
        (
            MUSIC / "Lucrecia Dalt/Anticlines (2018)/10 Helio Tanz.flac",
            PurePosixPath("Music/Lucrecia Dalt/Anticlines (2018)/10 Helio Tanz.flac"),
        ),
        (
            MUSIC / "Steve Reich/music_archive/01.flac",
            PurePosixPath("Music/Steve Reich/music_archive/01.flac"),
        ),
        (Path("/elsewhere/a.flac"), None),
    ],
    ids=["archive-stripped", "kept", "inner-archive-kept", "outside"],
)
def test_card_path(
    tmp_path: Path, item_path: Path, expected: PurePosixPath | None
) -> None:
    assert card_path(item_path, make_settings(tmp_path)) == expected


def test_music_root_setting(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, 'music_root = "Audio/Beets"')
    assert card_path(MUSIC / "a/b.mp3", settings) == PurePosixPath(
        "Audio/Beets/a/b.mp3"
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("05 Movement I \U0001d158\U0001d165=176.mp3", "05 Movement I \u2669=176.mp3"),
        ("05 Movement I \U0001d15f=176.mp3", "05 Movement I \u2669=176.mp3"),
        ("05 Movement I \U0001f3b5.mp3", "05 Movement I \U0001f3b5.mp3"),
        ("05 Movement\uff1a I.mp3", "05 Movement\uff1a I.mp3"),
    ],
    ids=["decomposed", "composed", "other-astral", "bmp-fullwidth"],
)
def test_components_are_mapped(tmp_path: Path, name: str, expected: str) -> None:
    folder = "Steve Reich/Tehillim \uff0f Three Movements (1995) \U0001d15f"
    path = card_path(MUSIC / folder / name, make_settings(tmp_path))
    assert path == PurePosixPath(
        "Music/Steve Reich/Tehillim \uff0f Three Movements (1995) \u2669", expected
    )
