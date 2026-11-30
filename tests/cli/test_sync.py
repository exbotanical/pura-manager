import hashlib
from typing import TYPE_CHECKING

import pytest

from pura_manager.card.manifest import ManifestStore
from pura_manager.cli.commands.sync import sync
from pura_manager.cli.render import safe_to_eject
from pura_manager.devices.shanling_m0_pura import IMPORT_REMINDER, UPDATE_REMINDER
from pura_manager.runtime.errors import ExitCode
from tests.cli.card_harness import rename_on_card
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def _verified(card_env: CardEnvironment) -> dict[str, bool]:
    store = ManifestStore(card_env.card, CARD_UUID)
    loaded = store.load()
    return {
        path: hashlib.sha256((card_env.card / path).read_bytes()).hexdigest()
        == entry.card_sha256
        for path, entry in loaded.manifest.files.items()
    }


def test_first_sync_writes_audio_art_and_playlists(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    result = card_env.run(_sync)
    lines = result.out.splitlines()
    assert (result.code, lines[-1], _verified(card_env)) == (
        ExitCode.OK,
        safe_to_eject(card_env.card),
        {
            "Music/Steve Reich/Drumming (1971)/01 Part I.flac": True,
            "Music/Steve Reich/Drumming (1971)/02 Part II.flac": True,
            "Music/Steve Reich/Music for 18 Musicians (1978)/01 Pulses.mp3": True,
            "_explaylist_data/Genre - American Minimalism.m3u": True,
            "_explaylist_data/Genre - Process Music.m3u": True,
        },
    )


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        (("--album", "Anticlines"), [UPDATE_REMINDER, IMPORT_REMINDER]),
        (
            ("--album", "Drumming", "--exclude"),
            [
                UPDATE_REMINDER,
                IMPORT_REMINDER,
                "delete playlist Genre - Process Music on the player",
            ],
        ),
        (None, []),
    ],
    ids=["playlist-written", "playlist-deleted", "no-change"],
)
def test_reminders(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    second: tuple[str, ...] | None,
    expected: list[str],
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = card_env.run(_sync)
    if second is not None:
        card_env.select(capsys, *second)
    lines = card_env.run(_sync).out.splitlines()
    observed = [
        line
        for line in lines
        if line.startswith(("run System", "then My", "delete playlist"))
    ]
    assert observed == expected


def test_audio_only_reminder(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = card_env.run(_sync)
    (card_env.card / "Music/Steve Reich/Drumming (1971)/01 Part I.flac").unlink()
    lines = card_env.run(_sync).out.splitlines()
    assert [line for line in lines if line in (UPDATE_REMINDER, IMPORT_REMINDER)] == [
        UPDATE_REMINDER
    ]


def test_library_unchanged(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    beets = card_env.env.beets
    beets.lock_down()
    before = (
        hashlib.sha256(beets.database.read_bytes()).hexdigest(),
        beets.database.stat().st_mtime_ns,
        sorted(path.name for path in beets.root.iterdir()),
    )
    result = card_env.run(_sync)
    after = (
        hashlib.sha256(beets.database.read_bytes()).hexdigest(),
        beets.database.stat().st_mtime_ns,
        sorted(path.name for path in beets.root.iterdir()),
    )
    beets.unlock()
    assert (result.code, after) == (ExitCode.OK, before)


def test_case_only_rename(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = card_env.run(_sync)
    rename_on_card(card_env, "Music/Steve Reich", "Music/steve reich")
    result = card_env.run(_sync)
    assert (
        result.code,
        sorted(path.name for path in (card_env.card / "Music").iterdir()),
        all(_verified(card_env).values()),
        "remove directory Music/steve reich (case change)" in result.out,
    ) == (ExitCode.OK, ["Steve Reich"], True, True)


def test_case_only_rename_with_an_unmanaged_file_blocks(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = card_env.run(_sync)
    rename_on_card(card_env, "Music/Steve Reich", "Music/steve reich")
    _ = (card_env.card / "Music/steve reich/notes.txt").write_bytes(b"mine")
    result = card_env.run(_sync)
    assert (result.code, result.out.startswith("error: conflict")) == (
        ExitCode.FAILURE,
        True,
    )
