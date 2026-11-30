import logging
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

log = logging.getLogger(__name__)

STDERR_TAIL_LINES = 20


@dataclass(frozen=True, slots=True)
class CompletedCommand:
    argv: tuple[str, ...]
    returncode: int
    stdout: bytes
    stderr: bytes


class CommandRunner(Protocol):
    def run(self, argv: Sequence[str]) -> CompletedCommand: ...


class SubprocessRunner:
    def run(self, argv: Sequence[str]) -> CompletedCommand:
        command = tuple(argv)
        log.debug("run %s", command)
        # A child in its own process group receives no SIGINT from the terminal.
        completed = subprocess.run(  # noqa: S603
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            process_group=0,
        )
        if completed.returncode != 0:
            tail = completed.stderr.decode(errors="replace").splitlines()
            log.info(
                "%s exited with status %d; stderr: %s",
                command,
                completed.returncode,
                tail[-STDERR_TAIL_LINES:],
            )
        return CompletedCommand(
            command, completed.returncode, completed.stdout, completed.stderr
        )
