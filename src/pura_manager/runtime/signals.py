import signal
from contextlib import contextmanager
from typing import TYPE_CHECKING

from pura_manager.runtime.errors import AbortedError, ExitCode, TerminatedError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from types import FrameType

SHUTDOWN_SIGNALS = (signal.SIGINT, signal.SIGTERM)
DRAIN_NOTICE = "finishing the current file; press Ctrl+C again to abort"
ABORT_NOTICE = "aborting"
WAIT_NOTICE = "aborting; wait"
SIGNALS_TO_ABORT = 2


class ShutdownController:
    """Two-stage SIGINT and SIGTERM handling: the first drains, the second aborts."""

    def __init__(self, notify: Callable[[str], None]) -> None:
        self._notify: Callable[[str], None] = notify
        self._received: list[signal.Signals] = []

    @contextmanager
    def installed(self) -> Generator[None]:
        previous = {signum: signal.getsignal(signum) for signum in SHUTDOWN_SIGNALS}
        for signum in SHUTDOWN_SIGNALS:
            _ = signal.signal(signum, self._handle)
        try:
            yield
        finally:
            for signum, handler in previous.items():
                _ = signal.signal(signum, handler)

    def receive(self, signum: signal.Signals) -> None:
        self._received.append(signum)
        count = len(self._received)
        if count < SIGNALS_TO_ABORT:
            self._notify(DRAIN_NOTICE)
        elif count == SIGNALS_TO_ABORT:
            self._notify(ABORT_NOTICE)
        else:
            self._notify(WAIT_NOTICE)

    @property
    def draining(self) -> bool:
        return bool(self._received)

    @property
    def aborting(self) -> bool:
        return len(self._received) >= SIGNALS_TO_ABORT

    def checkpoint(self) -> None:
        if not self.aborting:
            return
        if self._received[0] == signal.SIGTERM:
            raise TerminatedError
        raise AbortedError

    def exit_code(self) -> ExitCode | None:
        if not self._received:
            return None
        if self._received[0] == signal.SIGTERM:
            return ExitCode.TERMINATED
        return ExitCode.INTERRUPTED

    def _handle(self, signum: int, _frame: FrameType | None) -> None:
        self.receive(signal.Signals(signum))
