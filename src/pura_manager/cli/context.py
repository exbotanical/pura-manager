import os
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Self

from music_manager_runtime.cli import write_notice
from music_manager_runtime.dependencies import ensure_programs
from music_manager_runtime.lock import Flock
from music_manager_runtime.progress import (
    HeartbeatProgress,
    ProgressSink,
    ProgressState,
    RichProgress,
    redraws_in_place,
)
from rich.console import Console

from pura_manager.adapters.beets_library import open_library
from pura_manager.adapters.kernel import syncfs
from pura_manager.card.eject import read_block_stat
from pura_manager.card.identity import CardLocator, MountedCard, device_of
from pura_manager.cli.prompts import confirm
from pura_manager.dirs import APP_NAME
from pura_manager.selection.store import RuleStore
from pura_manager.sync.session import SyncInputs
from pura_manager.tools import LSBLK, Tool

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from types import TracebackType

    from music_manager_runtime.dependencies import ExternalProgram
    from music_manager_runtime.errors import ConfigError
    from music_manager_runtime.processes import CommandRunner, ToolSet
    from music_manager_runtime.signals import ShutdownController

    from pura_manager.config.model import Settings
    from pura_manager.dirs import PuraManagerDirs
    from pura_manager.library.reader import LibraryReader


def open_reader(context: AppContext) -> LibraryReader:
    return context.resources.enter_context(open_library(context.settings.library))


@dataclass
class AppContext:
    """The services one command invocation shares; built once per process."""

    loaded: Settings | ConfigError
    dirs: PuraManagerDirs
    runner: CommandRunner
    shutdown: ShutdownController
    verbose: bool = False
    quiet: bool = False
    output: Console = field(default_factory=lambda: Console(soft_wrap=True))
    notices: Console = field(
        default_factory=lambda: Console(stderr=True, soft_wrap=True)
    )
    ask: Callable[[Console, str], bool] = confirm
    stat_device: Callable[[Path], int] = device_of
    lstat: Callable[[Path], os.stat_result] = os.lstat
    read_stat: Callable[[str], str] = read_block_stat
    syncfs: Callable[[int], None] = syncfs
    library_opener: Callable[[AppContext], LibraryReader] = open_reader
    resources: ExitStack = field(default_factory=ExitStack)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        self.resources.close()

    @property
    def settings(self) -> Settings:
        if isinstance(self.loaded, Exception):
            raise self.loaded
        return self.loaded

    def emit(self, line: str) -> None:
        self.output.out(line, highlight=False)

    def notify(self, message: str) -> None:
        write_notice(self.notices, APP_NAME, message)

    def confirm(self, question: str) -> bool:
        return self.ask(self.notices, question)

    def progress(self) -> ProgressSink:
        if self.quiet:
            return ProgressState()
        if redraws_in_place(self.notices):
            return RichProgress(self.notices, prefix=APP_NAME, verbose=self.verbose)
        return HeartbeatProgress(
            self.notices.out,
            self.settings.output.heartbeat_seconds,
            prefix=APP_NAME,
            verbose=self.verbose,
        )

    def tools(self, *programs: ExternalProgram[Tool]) -> ToolSet[Tool]:
        """Return the paths of ``programs``, or raise naming each unusable one."""
        return ensure_programs(programs, self.runner)

    def locate_card(self) -> MountedCard:
        settings = self.settings.card
        tools = self.tools(LSBLK)
        return CardLocator(self.runner, tools, settings, self.stat_device).locate()

    def sync_inputs(self, card: MountedCard) -> SyncInputs:
        return SyncInputs(
            self.settings, card, self.library, self.rules, self.playlist_dir
        )

    def sync_mount(self, mount: Path) -> None:
        """Write back the card filesystem; a writeback error raises OSError."""
        descriptor = os.open(mount, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.syncfs(descriptor)
        finally:
            os.close(descriptor)

    def card_lock(self, *, shared: bool) -> Flock:
        return Flock(self.dirs.card_lock(self.settings.card.uuid), shared=shared)

    @cached_property
    def library(self) -> LibraryReader:
        return self.library_opener(self)

    @property
    def playlist_dir(self) -> Path:
        return self.settings.playlists.source_dir or self.dirs.playlists_dir

    @cached_property
    def rules(self) -> RuleStore:
        return RuleStore(self.dirs.rules_file)
