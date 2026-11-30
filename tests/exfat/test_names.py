import pytest

from pura_manager.exfat.names import (
    NameProblem,
    code_points_above,
    collision_key,
    map_component,
    validate_component,
)
from pura_manager.exfat.upcase import UpcaseTable

ASTRAL = "\U0001f3b5"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a:b", [NameProblem.FORBIDDEN_CHARACTER]),
        ("x.", [NameProblem.TRAILING_DOT]),
        ("x ", [NameProblem.TRAILING_SPACE]),
        (" x", [NameProblem.LEADING_SPACE]),
        ("..", [NameProblem.DOT_NAME]),
        (".", [NameProblem.DOT_NAME]),
        ("", [NameProblem.EMPTY]),
        ("\x1f", [NameProblem.FORBIDDEN_CHARACTER]),
        ("é" * 255, []),
        ("é" * 256, [NameProblem.TOO_LONG]),
        (ASTRAL * 127 + "a", []),
        (ASTRAL * 128, [NameProblem.TOO_LONG]),
        ("a" * 188, []),
        (".hidden", []),
        ("10 Helio Tanz.flac", []),
    ],
)
def test_validate(name: str, expected: list[NameProblem]) -> None:
    assert validate_component(name) == expected


@pytest.mark.parametrize(
    ("first", "second", "collide"),
    [
        ("é", "É", True),
        ("Straße", "STRASSE", False),
        ("\u00e9", "e\u0301", True),
        ("a", "b", False),
        ("Music", "MUSIC", True),
    ],
)
def test_collision(first: str, second: str, *, collide: bool) -> None:
    table = UpcaseTable.load()
    assert (collision_key(first, table) == collision_key(second, table)) is collide


DEFAULT_REPLACE = {
    "\U0001d158\U0001d165": "\u2669",
    "\U0001d15f": "\u2669",
    ":": "\uff1a",
}


@pytest.mark.parametrize(
    ("name", "replace", "expected"),
    [
        ("I \U0001d158\U0001d165=176.mp3", DEFAULT_REPLACE, "I \u2669=176.mp3"),
        ("I \U0001d15f=176.mp3", DEFAULT_REPLACE, "I \u2669=176.mp3"),
        ("x \U0001f3b5.mp3", DEFAULT_REPLACE, "x \U0001f3b5.mp3"),
        (
            "Tehillim \uff0f Movement\uff1a I",
            DEFAULT_REPLACE,
            "Tehillim \uff0f Movement\uff1a I",
        ),
        ("a:b", DEFAULT_REPLACE, "a\uff1ab"),
        ("aab", {"a": "Y", "ab": "X"}, "YX"),
        ("cafe\u0301", {}, "caf\u00e9"),
    ],
    ids=[
        "decomposed-note",
        "composed-note",
        "other-astral-kept",
        "bmp-fullwidth-untouched",
        "single-character",
        "longest-key-first",
        "nfc",
    ],
)
def test_map_component(name: str, replace: dict[str, str], expected: str) -> None:
    assert map_component(name, replace) == expected


def test_code_points_above() -> None:
    assert code_points_above("a\U0001f3b5\U0001f3b5\uff0f", 0xFFFF) == [
        "U+1F3B5 MUSICAL NOTE"
    ]
