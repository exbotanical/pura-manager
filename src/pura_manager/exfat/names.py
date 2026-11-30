import re
import unicodedata
from enum import StrEnum
from functools import cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pura_manager.exfat.upcase import UpcaseTable

# exFAT specification 7.7.3 forbids these and U+0000 to U+001F.
FORBIDDEN_CHARACTERS = frozenset('"*/:<>?\\|')
FIRST_PRINTABLE = 0x20
MAX_NAME_UNITS = 255
UTF16_UNIT_BYTES = 2


class NameProblem(StrEnum):
    EMPTY = "empty name"
    DOT_NAME = "'.' or '..'"
    FORBIDDEN_CHARACTER = "forbidden character"
    TRAILING_DOT = "trailing dot"
    TRAILING_SPACE = "trailing space"
    LEADING_SPACE = "leading space"
    TOO_LONG = "longer than 255 UTF-16 units"


def validate_component(name: str) -> list[NameProblem]:
    if not name:
        return [NameProblem.EMPTY]
    if name in {".", ".."}:
        return [NameProblem.DOT_NAME]
    checks = (
        (NameProblem.FORBIDDEN_CHARACTER, any(map(_forbidden, name))),
        (NameProblem.TRAILING_DOT, name.endswith(".")),
        (NameProblem.TRAILING_SPACE, name.endswith(" ")),
        (NameProblem.LEADING_SPACE, name.startswith(" ")),
        (NameProblem.TOO_LONG, utf16_units(name) > MAX_NAME_UNITS),
    )
    return [problem for problem, failed in checks if failed]


def map_component(name: str, replace: Mapping[str, str]) -> str:
    """Apply ``replace`` to ``name``, longest key first, then normalise to NFC."""
    if replace:
        pattern = _replace_pattern(tuple(replace))
        name = pattern.sub(lambda match: replace[match.group()], name)
    return unicodedata.normalize("NFC", name)


def code_points_above(name: str, highest: int) -> list[str]:
    """Return each character of ``name`` above ``highest`` as ``U+XXXX NAME``."""
    return [
        f"U+{ord(character):04X} {unicodedata.name(character, 'unnamed')}"
        for character in dict.fromkeys(name)
        if ord(character) > highest
    ]


def utf16_units(name: str) -> int:
    return len(name.encode("utf-16-le")) // UTF16_UNIT_BYTES


def collision_key(name: str, table: UpcaseTable) -> tuple[int, ...]:
    """Return the key under which exFAT treats two names as the same name."""
    encoded = unicodedata.normalize("NFC", name).encode("utf-16-le")
    return tuple(
        table.upcase_unit(
            int.from_bytes(encoded[offset : offset + UTF16_UNIT_BYTES], "little")
        )
        for offset in range(0, len(encoded), UTF16_UNIT_BYTES)
    )


def _forbidden(character: str) -> bool:
    return ord(character) < FIRST_PRINTABLE or character in FORBIDDEN_CHARACTERS


@cache
def _replace_pattern(keys: tuple[str, ...]) -> re.Pattern[str]:
    ordered = sorted(keys, key=len, reverse=True)
    return re.compile("|".join(map(re.escape, ordered)))
