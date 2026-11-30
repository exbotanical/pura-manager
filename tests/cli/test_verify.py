from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.testing import FLOCK_HOLDER, hold_lock

from pura_manager.card.manifest import Intent, ManifestStore
from pura_manager.cli.commands.sync import sync
from pura_manager.cli.commands.verify import verify
from pura_manager.cli.exit_codes import ExitCode
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment

TRACK = "Music/Lucrecia Dalt/Anticlines (2018)/10 Helio Tanz.m4a"


def _verify(ctx: AppContext) -> object:
    return verify(ctx=ctx)


def _synced(card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]) -> Path:
    card_env.select(capsys, "--album", "Anticlines")
    assert card_env.run(lambda ctx: sync(ctx=ctx)).code == ExitCode.OK
    return card_env.card / TRACK


def _missing(path: Path) -> None:
    path.unlink()


def _resize(path: Path) -> None:
    _ = path.write_bytes(path.read_bytes() + b"x")


def _flip(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[-1] ^= 0xFF
    _ = path.write_bytes(bytes(data))


@pytest.mark.parametrize(
    ("damage", "kind"),
    [(_missing, "missing"), (_resize, "size"), (_flip, "hash")],
    ids=["missing", "size", "hash"],
)
def test_reports_mismatch(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    kind: str,
) -> None:
    damage(_synced(card_env, capsys))
    result = card_env.run(_verify)
    assert (result.code, result.out.splitlines()) == (
        ExitCode.FAILURE,
        [f"{kind} {TRACK}", "verified 2 files; 1 differ; 0 pending"],
    )


def test_clean_card_exit_0(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = _synced(card_env, capsys)
    result = card_env.run(_verify)
    assert (result.code, result.out) == (
        ExitCode.OK,
        "verified 2 files; 0 differ; 0 pending\n",
    )


def test_refused_while_sync_holds_the_lock(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = _synced(card_env, capsys)
    lock = card_env.env.dirs.card_lock(CARD_UUID)
    holder = hold_lock(FLOCK_HOLDER, lock, "exclusive", card_env.env.root)
    try:
        result = card_env.run(_verify)
    finally:
        _ = holder.release()
    assert result.code == ExitCode.FAILURE


@pytest.mark.parametrize("on_card", [b"new bytes", None], ids=["replaced", "absent"])
def test_pending_intent_is_reported_not_counted(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str], on_card: bytes | None
) -> None:
    track = _synced(card_env, capsys)
    store = ManifestStore(card_env.card, CARD_UUID)
    previous = store.load().manifest.files[TRACK]
    new = previous.model_copy(update={"card_sha256": "0" * 64})
    store.append(Intent(path=TRACK, entry=new, previous=previous), fsync=True)
    store.append(Intent(path="Music/new.flac", entry=new, previous=None), fsync=True)
    if on_card is None:
        track.unlink()
    else:
        _ = track.write_bytes(on_card)
    result = card_env.run(_verify)
    assert (result.code, result.out.splitlines()) == (
        ExitCode.OK,
        [
            f"pending {TRACK} (interrupted write; run sync to resolve)",
            "pending Music/new.flac (interrupted write; run sync to resolve)",
            "verified 1 file; 0 differ; 2 pending",
        ],
    )
