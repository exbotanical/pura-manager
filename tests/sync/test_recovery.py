import hashlib
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from pura_manager.card.manifest import AudioEntry, Intent, ManifestStore, Wrote
from pura_manager.card.scan import PARTIAL_SUFFIX
from pura_manager.cli.commands.sync import sync
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.runtime.fs import sha256_bytes
from pura_manager.sync.session import prepare_sync
from tests.cli.card_harness import rename_on_card
from tests.cli.harness import CARD_UUID
from tests.sync.crash import CrashAfter, SimulatedCrash

if TYPE_CHECKING:
    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment

MAX_CRASH_POINTS = 24
UNMANAGED = {
    "loose.txt": b"mine",
    "Music/Steve Reich/notes.txt": b"also mine",
}
UNMANAGED_NAMES = tuple(UNMANAGED)


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def _prepare(card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]) -> None:
    """Sync two albums, then change the selection and the transform settings."""
    card_env.select(capsys, "--artist", "Steve Reich")
    assert card_env.run(_sync).code == ExitCode.OK
    for name, data in UNMANAGED.items():
        _ = (card_env.card / name).write_bytes(data)
    card_env.select(capsys, "--album", "Drumming", "--exclude")
    card_env.select(capsys, "--album", "Anticlines")
    with card_env.env.config.open("a") as config:
        _ = config.write("[transform]\nart_max_px = 900\n")


def _consistent(
    card_env: CardEnvironment, unmanaged_names: tuple[str, ...] = UNMANAGED_NAMES
) -> tuple[bool, list[str], dict[str, bytes]]:
    loaded = ManifestStore(card_env.card, CARD_UUID).load()
    hashes_match = all(
        hashlib.sha256((card_env.card / path).read_bytes()).hexdigest()
        == entry.card_sha256
        for path, entry in loaded.manifest.files.items()
    )
    partials = [str(path) for path in card_env.card.rglob(f"*{PARTIAL_SUFFIX}")]
    unmanaged = {name: (card_env.card / name).read_bytes() for name in unmanaged_names}
    return hashes_match and not loaded.pending, partials, unmanaged


def test_crash_points_counted(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare(card_env, capsys)
    counter = CrashAfter(card_env.card, None)
    counter.install(monkeypatch)
    assert card_env.run(_sync).code == ExitCode.OK
    assert 15 <= counter.count <= MAX_CRASH_POINTS


@pytest.mark.parametrize("k", range(MAX_CRASH_POINTS))
def test_crash_matrix(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    k: int,
) -> None:
    _prepare(card_env, capsys)
    with monkeypatch.context() as patched:
        CrashAfter(card_env.card, k).install(patched)
        with suppress(SimulatedCrash):
            _ = card_env.run(_sync)
    result = card_env.run(_sync)
    assert (result.code, _consistent(card_env)) == (
        ExitCode.OK,
        (True, [], UNMANAGED),
    )


TRACK = "Music/Lucrecia Dalt/Anticlines (2018)/10 Helio Tanz.m4a"


def _entry(data: bytes) -> AudioEntry:
    return AudioEntry(
        source="/old.m4a",
        source_size=1,
        source_mtime_ns=1,
        source_sha256="s",
        genre=None,
        transform_version="0:old",
        card_size=len(data),
        card_sha256=sha256_bytes(data),
    )


@pytest.mark.parametrize(
    ("on_card", "expected"),
    [(b"new", b"new"), (b"previous", b"previous"), (None, None), (b"other", None)],
    ids=["new", "previous", "absent", "other"],
)
def test_intent_resolution(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    on_card: bytes | None,
    expected: bytes | None,
) -> None:
    card_env.select(capsys, "--album", "Anticlines")
    store = ManifestStore(card_env.card, CARD_UUID)
    _ = store.load()
    store.append(
        Intent(path=TRACK, entry=_entry(b"previous"), previous=None), fsync=True
    )
    store.append(Wrote(path=TRACK), fsync=False)
    store.append(
        Intent(path=TRACK, entry=_entry(b"new"), previous=_entry(b"previous")),
        fsync=True,
    )
    target = card_env.card / TRACK
    target.parent.mkdir(parents=True)
    if on_card is not None:
        _ = target.write_bytes(on_card)
    ctx = card_env.context()
    with ctx:
        recovery = prepare_sync(ctx.sync_inputs(ctx.locate_card())).recovery
    managed = recovery.managed.get(TRACK)
    result = card_env.run(_sync)
    assert (
        None if managed is None else managed.card_sha256,
        result.code,
        _consistent(card_env, ()),
    ) == (
        None if expected is None else sha256_bytes(expected),
        ExitCode.OK,
        (True, [], {}),
    )


RENAME_CRASH_POINTS = 26
RENAME_UNMANAGED = {"loose.txt": b"mine", "Music/other.txt": b"also mine"}


def _prepare_rename(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sync an artist, then make the card hold it under a lower-case folder."""
    card_env.select(capsys, "--artist", "Steve Reich")
    assert card_env.run(_sync).code == ExitCode.OK
    for name, data in RENAME_UNMANAGED.items():
        _ = (card_env.card / name).write_bytes(data)
    rename_on_card(card_env, "Music/Steve Reich", "Music/steve reich")


def test_rename_crash_points_counted(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_rename(card_env, capsys)
    counter = CrashAfter(card_env.card, None)
    counter.install(monkeypatch)
    assert card_env.run(_sync).code == ExitCode.OK
    assert 15 <= counter.count <= RENAME_CRASH_POINTS


@pytest.mark.parametrize("k", range(RENAME_CRASH_POINTS))
def test_rename_crash_matrix(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    k: int,
) -> None:
    _prepare_rename(card_env, capsys)
    with monkeypatch.context() as patched:
        CrashAfter(card_env.card, k).install(patched)
        with suppress(SimulatedCrash):
            _ = card_env.run(_sync)
    result = card_env.run(_sync)
    music = sorted(path.name for path in (card_env.card / "Music").iterdir())
    assert (
        result.code,
        _consistent(card_env, tuple(RENAME_UNMANAGED)),
        music,
    ) == (
        ExitCode.OK,
        (True, [], RENAME_UNMANAGED),
        ["Steve Reich", "other.txt"],
    )
