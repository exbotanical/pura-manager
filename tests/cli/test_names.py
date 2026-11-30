from typing import TYPE_CHECKING

from pura_manager.card.manifest import ManifestStore
from pura_manager.cli.commands.sync import sync
from pura_manager.runtime.errors import ExitCode
from tests.beets_fixture import AlbumSpec, TrackSpec
from tests.cli.card_harness import make_card_environment, rename_on_card
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from pura_manager.cli.context import AppContext

FOLDER = "Steve Reich/Tehillim \uff0f Three Movements (1995)"
DECOMPOSED = "Three Movements\uff1a Movement I \U0001d158\U0001d165=176"
COMPOSED = "Three Movements\uff1a Movement II \U0001d15f=88"
ALBUM = AlbumSpec(
    "Steve Reich",
    "Tehillim / Three Movements",
    FOLDER,
    (
        TrackSpec(DECOMPOSED, 5, format="MP3", extension="mp3"),
        TrackSpec(COMPOSED, 6, format="MP3", extension="mp3"),
    ),
    genres=("American Minimalism",),
)
CARD_FOLDER = f"Music/{FOLDER}"
MAPPED = [
    "05 Three Movements\uff1a Movement I \u2669=176.mp3",
    "06 Three Movements\uff1a Movement II \u2669=88.mp3",
]
OLD = [f"05 {DECOMPOSED}.mp3", f"06 {COMPOSED}.mp3"]


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def test_resync_replaces_names_the_player_cannot_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    card_env = make_card_environment(tmp_path, monkeypatch, albums=(ALBUM,))
    card_env.select(capsys, "--artist", "Steve Reich")
    assert card_env.run(_sync).code == ExitCode.OK
    for mapped, old in zip(MAPPED, OLD, strict=True):
        rename_on_card(card_env, f"{CARD_FOLDER}/{mapped}", f"{CARD_FOLDER}/{old}")
    before = sorted(ManifestStore(card_env.card, CARD_UUID).load().manifest.files)
    result = card_env.run(_sync)
    after = sorted(ManifestStore(card_env.card, CARD_UUID).load().manifest.files)
    playlist = card_env.card / "_explaylist_data/Genre - American Minimalism.m3u"
    assert (
        result.code,
        [line for line in result.out.splitlines() if line.startswith("delete ")],
        sorted(path.name for path in (card_env.card / CARD_FOLDER).iterdir()),
        before[:2],
        after,
        playlist.read_bytes().decode().splitlines(),
    ) == (
        ExitCode.OK,
        [f"delete {CARD_FOLDER}/{old}" for old in OLD],
        MAPPED,
        [f"{CARD_FOLDER}/{old}" for old in OLD],
        [
            *(f"{CARD_FOLDER}/{mapped}" for mapped in MAPPED),
            f"_explaylist_data/{playlist.name}",
        ],
        ["A:\\" + "\\".join(f"{CARD_FOLDER}/{mapped}".split("/")) for mapped in MAPPED],
    )
