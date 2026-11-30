import re
from enum import StrEnum

from music_manager_runtime.dependencies import ExternalProgram
from packaging.specifiers import SpecifierSet


class Tool(StrEnum):
    LSBLK = "lsblk"
    UDISKSCTL = "udisksctl"


# util-linux 2.37 added the MOUNTPOINTS column that locating the card reads.
LSBLK = ExternalProgram(
    Tool.LSBLK,
    ("--version",),
    re.compile(r"util-linux (?P<version>\S+)"),
    SpecifierSet(">=2.37"),
)
# udisks 2.1.3 added the power-off verb. udisksctl prints no version of its own;
# the Manager object reports the version of the udisks daemon.
UDISKSCTL = ExternalProgram(
    Tool.UDISKSCTL,
    ("info", "-p", "Manager"),
    re.compile(r"^\s*Version:\s+(?P<version>\S+)", re.MULTILINE),
    SpecifierSet(">=2.1.3"),
)
PROGRAMS = (LSBLK, UDISKSCTL)
