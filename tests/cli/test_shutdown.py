import signal
from io import StringIO

from rich.console import Console

from pura_manager.cli.main import shutdown_controller


def test_the_first_signal_prints_the_drain_notice() -> None:
    stream = StringIO()
    shutdown = shutdown_controller(Console(file=stream, width=200))
    shutdown.receive(signal.SIGINT)
    assert stream.getvalue() == (
        "pura-manager: finishing the current file; press Ctrl+C again to abort\n"
    )
