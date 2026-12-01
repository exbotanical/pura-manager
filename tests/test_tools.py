from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.dependencies import (
    ExternalProgram,
    Severity,
    inspect_programs,
)
from music_manager_runtime.testing import RecordedRunner, Recording, fake_tools

from pura_manager.tools import LSBLK, UDISKSCTL, Tool

if TYPE_CHECKING:
    from pathlib import Path

# The start of `udisksctl info -p Manager` from udisks 2.10.1, with the version
# replaced by a placeholder.
UDISKS_MANAGER = b"""/org/freedesktop/UDisks2/Manager:
  org.freedesktop.UDisks2.Manager:
    DefaultEncryptionType:      luks2
    SupportedFilesystems:       ext2
                                exfat
    Version:                    %s
  org.freedesktop.UDisks2.Manager.NVMe:
    HostID:
"""


@pytest.mark.parametrize(
    ("program", "stdout", "expected"),
    [
        (LSBLK, b"lsblk from util-linux 2.39.3\n", ("ok", "2.39.3")),
        (LSBLK, b"lsblk from util-linux 2.37\n", ("ok", "2.37")),
        (LSBLK, b"lsblk from util-linux 2.36.2\n", ("failure", "2.36.2")),
        (UDISKSCTL, UDISKS_MANAGER % b"2.10.1", ("ok", "2.10.1")),
        (UDISKSCTL, UDISKS_MANAGER % b"2.1.3", ("ok", "2.1.3")),
        (UDISKSCTL, UDISKS_MANAGER % b"2.1.2", ("failure", "2.1.2")),
    ],
)
def test_each_program_is_judged_by_the_version_it_prints(
    tmp_path: Path,
    program: ExternalProgram[Tool],
    stdout: bytes,
    expected: tuple[Severity, str],
) -> None:
    pattern = (f"*/{program.tool}", *program.arguments)
    runner = RecordedRunner([(pattern, Recording(stdout=stdout))])
    search_path = fake_tools(tmp_path, [program.tool])
    (status,) = inspect_programs([program], runner, search_path).statuses
    assert (status.severity, str(status.version)) == expected


# Each program declares a range, so a version it cannot read is a failure.
@pytest.mark.parametrize(
    ("program", "stdout"),
    [
        (LSBLK, b"lsblk from util-linux\n"),
        (LSBLK, b"lsblk from util-linux 2.x\n"),
        (UDISKSCTL, b""),
        (UDISKSCTL, UDISKS_MANAGER % b"unknown"),
    ],
)
def test_an_unreadable_version_fails(
    tmp_path: Path, program: ExternalProgram[Tool], stdout: bytes
) -> None:
    pattern = (f"*/{program.tool}", *program.arguments)
    runner = RecordedRunner([(pattern, Recording(stdout=stdout))])
    search_path = fake_tools(tmp_path, [program.tool])
    (status,) = inspect_programs([program], runner, search_path).statuses
    assert status.severity == "failure"
