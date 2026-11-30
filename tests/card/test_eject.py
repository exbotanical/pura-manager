from pathlib import Path

import pytest
from music_manager_runtime.processes import ToolSet
from music_manager_runtime.testing import RecordedRunner, Recording

from pura_manager.card.eject import Clock, Ejector
from pura_manager.card.identity import MountedCard
from pura_manager.errors import CardError
from pura_manager.tools import Tool

CARD = MountedCard(
    "/dev/sda1", "/dev/sda", Path("/media/card"), "9C33-6BBD", "usb", "", ""
)
UDISKSCTL_PATH = "/usr/bin/udisksctl"
UNMOUNT = (UDISKSCTL_PATH, "unmount", "-b", "/dev/sda1")
POWER_OFF = (UDISKSCTL_PATH, "power-off", "-b", "/dev/sda")


def _stat(in_flight: int) -> str:
    return f"   1 0 8 0 {in_flight * 3} 0 16 0 {in_flight} 4 4 0 0 0 0\n"


class FakeClock:
    def __init__(self) -> None:
        self.now: float = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _eject(
    recordings: list[tuple[tuple[str, ...], Recording]],
    environ: dict[str, str],
    stats: list[int],
) -> tuple[list[str], bool, list[Path]]:
    readings = iter(stats)
    synced: list[Path] = []
    fake = FakeClock()
    ejector = Ejector(
        RecordedRunner(recordings),
        ToolSet({Tool.UDISKSCTL: UDISKSCTL_PATH}),
        environ,
        lambda _: _stat(next(readings)),
        Clock(fake.monotonic, fake.sleep),
    )
    result = ejector.eject(CARD, synced.append)
    return result.lines, result.unmounted, synced


def test_unmount_then_power_off() -> None:
    lines, unmounted, synced = _eject(
        [(UNMOUNT, Recording()), (POWER_OFF, Recording())], {}, [2, 1, 0]
    )
    assert (unmounted, synced, lines) == (
        True,
        [CARD.mount],
        ["unmounted /dev/sda1", "powered off /dev/sda; remove the card"],
    )


def test_ssh_skips_power_off() -> None:
    lines, unmounted, _ = _eject(
        [(UNMOUNT, Recording())], {"SSH_CONNECTION": "1 2 3 4"}, [0]
    )
    assert (unmounted, lines) == (
        True,
        [
            "unmounted /dev/sda1",
            "power-off skipped in an ssh session; run: udisksctl power-off -b /dev/sda",
        ],
    )


def test_denied_prints_command() -> None:
    denied = Recording(returncode=1, stderr=b"Error unmounting: Not authorized\n")
    lines, unmounted, _ = _eject([(UNMOUNT, denied)], {}, [0])
    assert (unmounted, lines) == (
        False,
        [
            "Error unmounting: Not authorized",
            "unmount failed; run: udisksctl unmount -b /dev/sda1",
        ],
    )


def test_power_off_failure_prints_command() -> None:
    lines, unmounted, _ = _eject(
        [(UNMOUNT, Recording()), (POWER_OFF, Recording(returncode=1))], {}, [0]
    )
    assert (unmounted, lines[-1]) == (
        True,
        "power-off failed; run: udisksctl power-off -b /dev/sda",
    )


def test_inflight_timeout() -> None:
    with pytest.raises(CardError):
        _ = _eject([(UNMOUNT, Recording())], {}, [1] * 200)
