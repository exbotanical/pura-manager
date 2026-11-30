import os
import signal

import pytest

from pura_manager.runtime.errors import AbortedError, ExitCode, TerminatedError
from pura_manager.runtime.signals import (
    ABORT_NOTICE,
    DRAIN_NOTICE,
    WAIT_NOTICE,
    ShutdownController,
)

SIGINT = signal.SIGINT
SIGTERM = signal.SIGTERM
NO_NOTICES: list[str] = []


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        ((), (False, False, None, NO_NOTICES)),
        ((SIGINT,), (True, False, ExitCode.INTERRUPTED, [DRAIN_NOTICE])),
        ((SIGTERM,), (True, False, ExitCode.TERMINATED, [DRAIN_NOTICE])),
        (
            (SIGINT, SIGINT),
            (True, True, ExitCode.INTERRUPTED, [DRAIN_NOTICE, ABORT_NOTICE]),
        ),
        (
            (SIGTERM, SIGINT, SIGINT),
            (
                True,
                True,
                ExitCode.TERMINATED,
                [DRAIN_NOTICE, ABORT_NOTICE, WAIT_NOTICE],
            ),
        ),
    ],
)
def test_state_transitions(
    received: tuple[signal.Signals, ...],
    expected: tuple[bool, bool, ExitCode | None, list[str]],
) -> None:
    notices: list[str] = []
    controller = ShutdownController(notices.append)
    for signum in received:
        controller.receive(signum)
    observed = (controller.draining, controller.aborting, controller.exit_code())
    assert (*observed, notices) == expected


@pytest.mark.parametrize(
    ("first", "error"), [(SIGINT, AbortedError), (SIGTERM, TerminatedError)]
)
def test_checkpoint_raises_once_aborting(
    first: signal.Signals, error: type[AbortedError]
) -> None:
    controller = ShutdownController(lambda _: None)
    controller.receive(first)
    controller.checkpoint()
    controller.receive(SIGINT)
    with pytest.raises(error):
        controller.checkpoint()


def test_installed_routes_signals_and_restores_handlers() -> None:
    controller = ShutdownController(lambda _: None)
    previous = signal.getsignal(SIGINT)
    with controller.installed():
        os.kill(os.getpid(), SIGINT)
    assert (controller.draining, signal.getsignal(SIGINT)) == (True, previous)
