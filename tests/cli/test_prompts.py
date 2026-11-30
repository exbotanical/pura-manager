import io

import pytest
from rich.console import Console

from pura_manager.cli.prompts import confirm


@pytest.mark.parametrize(
    ("typed", "expected"), [("y\n", True), ("n\n", False), ("\n", False), ("", False)]
)
def test_confirm(
    monkeypatch: pytest.MonkeyPatch, typed: str, *, expected: bool
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(typed))
    console = Console(file=io.StringIO())
    assert confirm(console, "write 3 files?") is expected
