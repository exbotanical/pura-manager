import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from rich.filesize import decimal
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TaskID,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from pura_manager.runtime.dirs import APP_NAME

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import PurePath

    from rich.console import Console


class ProgressSink(Protocol):
    def begin(self, phase: str, files: int, total_bytes: int) -> None: ...

    def flushed(self, nbytes: int) -> None:
        """Count ``nbytes`` that the device reported written."""
        ...

    def file_done(self, path: PurePath, /) -> None: ...

    def end(self) -> None: ...


@dataclass(frozen=True, slots=True)
class ProgressSnapshot:
    phase: str
    files_done: int
    files_total: int
    bytes_done: int
    bytes_total: int


class ProgressState:
    """Counters that the writer updates and a reporting thread reads."""

    def __init__(self) -> None:
        self._lock: threading.Lock = threading.Lock()
        self._phase: str = ""
        self._files_total: int = 0
        self._bytes_total: int = 0
        self._files_done: int = 0
        self._bytes_done: int = 0

    def begin(self, phase: str, files: int, total_bytes: int) -> None:
        with self._lock:
            self._phase = phase
            self._files_total = files
            self._bytes_total = total_bytes
            self._files_done = 0
            self._bytes_done = 0

    def flushed(self, nbytes: int) -> None:
        with self._lock:
            self._bytes_done += nbytes

    def file_done(self, _path: PurePath, /) -> None:
        with self._lock:
            self._files_done += 1

    def end(self) -> None:
        pass

    def snapshot(self) -> ProgressSnapshot:
        with self._lock:
            return ProgressSnapshot(
                phase=self._phase,
                files_done=self._files_done,
                files_total=self._files_total,
                bytes_done=self._bytes_done,
                bytes_total=self._bytes_total,
            )


def render_heartbeat(snapshot: ProgressSnapshot) -> str:
    return (
        f"{APP_NAME}: {snapshot.phase} {snapshot.files_done} of"
        f" {snapshot.files_total} files, {decimal(snapshot.bytes_done)} of"
        f" {decimal(snapshot.bytes_total)} flushed"
    )


class HeartbeatProgress:
    """Emits one counter line every ``interval`` seconds."""

    def __init__(
        self,
        emit: Callable[[str], None],
        interval: float,
        *,
        verbose: bool,
        state: ProgressState | None = None,
    ) -> None:
        self._emit: Callable[[str], None] = emit
        self._interval: float = interval
        self._verbose: bool = verbose
        self._state: ProgressState = state or ProgressState()
        self._stop: threading.Event = threading.Event()
        self._thread: threading.Thread | None = None

    def begin(self, phase: str, files: int, total_bytes: int) -> None:
        self._state.begin(phase, files, total_bytes)
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._beat, name="heartbeat", daemon=True
        )
        self._thread.start()

    def flushed(self, nbytes: int) -> None:
        self._state.flushed(nbytes)

    def file_done(self, path: PurePath) -> None:
        self._state.file_done(path)
        if self._verbose:
            self._emit(f"{APP_NAME}: done {path}")

    def end(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    def _beat(self) -> None:
        while not self._stop.wait(self._interval):
            self._emit(render_heartbeat(self._state.snapshot()))


class RichProgress:
    """Shows flushed bytes, files done, rate, and ETA."""

    def __init__(self, console: Console, *, verbose: bool) -> None:
        self._verbose: bool = verbose
        self._progress: Progress = Progress(
            TextColumn("{task.description}"),
            BarColumn(),
            TextColumn("{task.fields[files]}"),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
            console=console,
            transient=True,
        )
        self._task: TaskID | None = None
        self._files_total: int = 0
        self._files_done: int = 0

    def begin(self, phase: str, files: int, total_bytes: int) -> None:
        self._files_total = files
        self._files_done = 0
        self._task = self._progress.add_task(
            phase, total=total_bytes, files=self._files_label()
        )
        self._progress.start()

    def flushed(self, nbytes: int) -> None:
        if self._task is not None:
            self._progress.update(self._task, advance=nbytes)

    def file_done(self, path: PurePath) -> None:
        self._files_done += 1
        if self._task is not None:
            self._progress.update(self._task, files=self._files_label())
        if self._verbose:
            self._progress.console.print(f"{APP_NAME}: done {path}", highlight=False)

    def end(self) -> None:
        self._progress.stop()
        if self._task is not None:
            self._progress.remove_task(self._task)
            self._task = None

    def _files_label(self) -> str:
        return f"{self._files_done}/{self._files_total} files"
