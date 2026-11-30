from io import StringIO
from pathlib import PurePosixPath
from threading import Event

from rich.console import Console

from pura_manager.runtime.progress import (
    HeartbeatProgress,
    ProgressState,
    RichProgress,
    render_heartbeat,
)


def test_heartbeat_line() -> None:
    state = ProgressState()
    state.begin("writing", 3, 3_000_000)
    state.flushed(400_000)
    state.flushed(600_000)
    state.file_done(PurePosixPath("Music/a.flac"))
    assert render_heartbeat(state.snapshot()) == (
        "pura-manager: writing 1 of 3 files, 1.0 MB of 3.0 MB flushed"
    )


def test_heartbeat_thread_emits_lines_while_the_phase_runs() -> None:
    lines: list[str] = []
    progress = HeartbeatProgress(lines.append, 0.01, verbose=True)
    progress.begin("writing", 1, 10)
    while not lines:
        _ = Event().wait(0.01)
    progress.flushed(10)
    progress.file_done(PurePosixPath("Music/a.flac"))
    progress.end()
    assert (lines[0], lines[-1]) == (
        "pura-manager: writing 0 of 1 files, 0 bytes of 10 bytes flushed",
        "pura-manager: done Music/a.flac",
    )


def test_rich_progress_prints_verbose_lines() -> None:
    stream = StringIO()
    console = Console(file=stream, force_terminal=True, width=120)
    progress = RichProgress(console, verbose=True)
    progress.begin("writing", 1, 10)
    progress.flushed(10)
    progress.file_done(PurePosixPath("Music/a.flac"))
    progress.end()
    assert "pura-manager: done Music/a.flac" in stream.getvalue()
