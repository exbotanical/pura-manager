import os
import shlex
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from music_manager_runtime.processes import capture

from pura_manager.errors import CardError
from pura_manager.tools import Tool

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from music_manager_runtime.processes import (
        CommandRunner,
        CompletedCommand,
        ToolSet,
    )

    from pura_manager.card.identity import MountedCard


SYS_BLOCK = Path(os.sep, "sys", "block")
# /sys/block/<disk>/stat field 9 (index 8) counts the requests in flight.
IN_FLIGHT_FIELD = 8
POLL_SECONDS = 0.2
WRITEBACK_TIMEOUT_SECONDS = 30.0
SSH_VARIABLE = "SSH_CONNECTION"


def read_block_stat(disk: str) -> str:
    return (SYS_BLOCK / PurePosixPath(disk).name / "stat").read_text()


@dataclass(frozen=True, slots=True)
class Clock:
    monotonic: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep


@dataclass
class EjectResult:
    lines: list[str] = field(default_factory=list[str])
    unmounted: bool = False


class Ejector:
    """Writes back the card, waits for the device to go idle, then unmounts it."""

    def __init__(
        self,
        runner: CommandRunner,
        tools: ToolSet[Tool],
        environ: Mapping[str, str],
        read_stat: Callable[[str], str] = read_block_stat,
        clock: Clock | None = None,
    ) -> None:
        self._runner: CommandRunner = runner
        self._udisksctl: str = tools.path(Tool.UDISKSCTL)
        self._environ: Mapping[str, str] = environ
        self._read_stat: Callable[[str], str] = read_stat
        self._clock: Clock = clock or Clock()

    def eject(
        self, card: MountedCard, sync_mount: Callable[[Path], None]
    ) -> EjectResult:
        result = EjectResult()
        sync_mount(card.mount)
        self._wait_idle(card.disk)
        unmount = ("unmount", "-b", card.partition)
        unmounted = self._udisks(unmount)
        if unmounted.returncode != 0:
            result.lines.extend(
                [
                    unmounted.stderr.decode(errors="replace").strip(),
                    f"unmount failed; run: {_shown(unmount)}",
                ]
            )
            return result
        result.unmounted = True
        result.lines.append(f"unmounted {card.partition}")
        power_off = ("power-off", "-b", card.disk)
        if SSH_VARIABLE in self._environ:
            result.lines.append(
                f"power-off skipped in an ssh session; run: {_shown(power_off)}"
            )
        elif self._udisks(power_off).returncode != 0:
            result.lines.append(f"power-off failed; run: {_shown(power_off)}")
        else:
            result.lines.append(f"powered off {card.disk}; remove the card")
        return result

    def _udisks(self, arguments: tuple[str, ...]) -> CompletedCommand:
        return capture(self._runner, (self._udisksctl, *arguments))

    def _wait_idle(self, disk: str) -> None:
        deadline = self._clock.monotonic() + WRITEBACK_TIMEOUT_SECONDS
        while int(self._read_stat(disk).split()[IN_FLIGHT_FIELD]):
            if self._clock.monotonic() >= deadline:
                message = f"{disk} still has requests in flight after 30 s"
                raise CardError(message)
            self._clock.sleep(POLL_SECONDS)


def _shown(arguments: tuple[str, ...]) -> str:
    """Return the udisksctl command line that a person can run."""
    return shlex.join((Tool.UDISKSCTL, *arguments))
