import re
from enum import StrEnum

from music_manager_runtime.dependencies import ExternalProgram
from packaging.specifiers import SpecifierSet


class Tool(StrEnum):
    LSBLK = "lsblk"
    UDISKSCTL = "udisksctl"


# util-linux 2.37 added the MOUNTPOINTS column that locating the card reads; --json
# and the other columns are older. "lsblk(8) provides new columns FSROOTS, and
# MOUNTPOINTS." in the 2.37 release notes:
# https://mirrors.edge.kernel.org/pub/linux/utils/util-linux/v2.37/v2.37-ReleaseNotes
LSBLK = ExternalProgram(
    Tool.LSBLK,
    ("--version",),
    re.compile(r"util-linux (?P<version>\S+)"),
    SpecifierSet(">=2.37"),
)
# udisks 2.1.3 added the power-off verb; unmount and info are older. "udisksctl:
# add power-off verb to power off drives" in the 2.1.3 section of the NEWS file:
# https://github.com/storaged-project/udisks/blob/cce1c428df2e6dbb7686e14d14a28496be4596e6/NEWS#L3294-L3308
# udisksctl prints no version of its own; the Manager object reports the version of
# the udisks daemon.
UDISKSCTL = ExternalProgram(
    Tool.UDISKSCTL,
    ("info", "-p", "Manager"),
    re.compile(r"^\s*Version:\s+(?P<version>\S+)", re.MULTILINE),
    SpecifierSet(">=2.1.3"),
)
PROGRAMS = (LSBLK, UDISKSCTL)
