from array import array
from dataclasses import dataclass
from importlib.resources import files
from typing import Self

RESOURCE = "upcase.bin"
# exFAT specification 7.2.5.1: the TableChecksum of the recommended table.
RECOMMENDED_CHECKSUM = 0xE619D30D
UNIT_COUNT = 0x10000
RUN_MARKER = 0xFFFF
CHECKSUM_MASK = 0xFFFFFFFF
HIGH_BIT = 0x80000000


def table_checksum(data: bytes) -> int:
    """Return the exFAT TableChecksum (specification 7.2.2) of ``data``."""
    checksum = 0
    for byte in data:
        rotated = (HIGH_BIT if checksum & 1 else 0) + (checksum >> 1)
        checksum = (rotated + byte) & CHECKSUM_MASK
    return checksum


@dataclass(frozen=True, slots=True)
class UpcaseTable:
    """The up-case mapping of every UTF-16 code unit."""

    units: array[int]

    @classmethod
    def load(cls) -> Self:
        data = files("pura_manager.exfat").joinpath(RESOURCE).read_bytes()
        if table_checksum(data) != RECOMMENDED_CHECKSUM:
            message = f"{RESOURCE} is not the recommended exFAT up-case table"
            raise RuntimeError(message)
        compressed = array("H")
        compressed.frombytes(data)
        return cls(_decompress(compressed))

    def upcase_unit(self, unit: int) -> int:
        return self.units[unit]


def _decompress(compressed: array[int]) -> array[int]:
    # An entry equal to its index, or a run marker followed by a count, maps
    # characters to themselves; any other entry is the up-case of its index.
    units = array("H")
    entries = iter(compressed)
    for entry in entries:
        index = len(units)
        if entry == RUN_MARKER and index != RUN_MARKER:
            units.extend(range(index, index + next(entries)))
        else:
            units.append(entry)
    if len(units) != UNIT_COUNT:
        message = f"{RESOURCE} maps {len(units)} code units"
        raise RuntimeError(message)
    return units
