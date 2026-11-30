from pathlib import Path

import pytest

import pura_manager

SOURCE = Path(pura_manager.__file__).parent
DEVICES = SOURCE / "devices"


@pytest.mark.parametrize("literal", ["_explaylist_data", "A:\\\\", "Update Music"])
def test_player_literals_only_in_devices(literal: str) -> None:
    found = [
        str(path.relative_to(SOURCE))
        for path in SOURCE.rglob("*")
        if path.suffix in {".py", ".toml"}
        and not path.is_relative_to(DEVICES)
        and literal in path.read_text(encoding="utf-8")
    ]
    assert found == []
