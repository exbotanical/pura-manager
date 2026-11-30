import signal
from typing import TYPE_CHECKING, override

from music_manager_runtime.signals import ShutdownController

from pura_manager.card.manifest import ManifestStore
from pura_manager.card.scan import PARTIAL_SUFFIX
from pura_manager.cli.commands.sync import sync
from pura_manager.cli.exit_codes import ExitCode
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    import pytest

    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment


class SignalledDuringFirstFile(ShutdownController):
    """Receives ``signals`` SIGINTs while the first file is being written."""

    def __init__(self, signals: int) -> None:
        super().__init__(lambda _: None)
        self._signals: int = signals

    @override
    def checkpoint(self) -> None:
        while self._signals:
            self._signals -= 1
            self.receive(signal.SIGINT)
        super().checkpoint()


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def _card_files(card_env: CardEnvironment) -> list[str]:
    return sorted(
        str(path.relative_to(card_env.card))
        for path in card_env.card.rglob("*")
        if path.is_file() and ".pura-manager" not in path.parts
    )


def test_first_signal_finishes_file(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    ctx = card_env.context(shutdown=SignalledDuringFirstFile(1))
    result = card_env.run(_sync, ctx)
    loaded = ManifestStore(card_env.card, CARD_UUID).load()
    first = "Music/Steve Reich/Drumming (1971)/01 Part I.flac"
    assert (
        result.code,
        _card_files(card_env),
        list(loaded.manifest.files),
        loaded.manifest.generation,
        "interrupted: run sync again to copy the rest" in result.out,
    ) == (ExitCode.INTERRUPTED, [first], [first], 1, True)


def test_second_signal_removes_partial(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    ctx = card_env.context(shutdown=SignalledDuringFirstFile(2))
    result = card_env.run(_sync, ctx)
    loaded = ManifestStore(card_env.card, CARD_UUID).load()
    partials = list(card_env.card.rglob(f"*{PARTIAL_SUFFIX}"))
    assert (result.code, _card_files(card_env), loaded.manifest.files, partials) == (
        ExitCode.INTERRUPTED,
        [],
        {},
        [],
    )
