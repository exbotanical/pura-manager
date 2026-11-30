from typing import TYPE_CHECKING

import pytest

from tests.cli.card_harness import CardEnvironment, make_card_environment
from tests.cli.harness import Environment, make_environment

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Environment:
    return make_environment(tmp_path, monkeypatch)


@pytest.fixture
def card_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CardEnvironment:
    return make_card_environment(tmp_path, monkeypatch)
