import inspect
from importlib import resources
from typing import TYPE_CHECKING, Protocol

import pytest

from pura_manager.cli.app import COMMANDS
from pura_manager.doctor import probes
from pura_manager.reconcile import checks
from pura_manager.transform.documents import FORMAT_DOCUMENTS

if TYPE_CHECKING:
    from types import ModuleType

# The beets formats in the library on eve (SPEC.md, "Facts gathered from eve").
LIBRARY_FORMATS = {"MP3", "AAC", "FLAC", "ALAC", "WAVE"}


def _implementations(module: ModuleType) -> set[str]:
    """Return the classes defined in ``module`` that have a name and a run method."""
    return {
        name
        for name, member in inspect.getmembers(module, inspect.isclass)
        if member.__module__ == module.__name__
        and Protocol not in member.__mro__
        and {"name", "run"} <= vars(member).keys()
    }


def _command_modules() -> set[str]:
    package = resources.files("pura_manager.cli.commands")
    return {
        entry.name.removesuffix(".py")
        for entry in package.iterdir()
        if entry.name.endswith(".py") and entry.name != "__init__.py"
    }


@pytest.mark.parametrize(
    ("registered", "expected"),
    [
        ({probe.__name__ for probe in probes.PROBES}, _implementations(probes)),
        ({check.__name__ for check in checks.PLAN_CHECKS}, _implementations(checks)),
        (set(FORMAT_DOCUMENTS), LIBRARY_FORMATS),
        (
            {path.split(":")[0].rsplit(".", 1)[1] for _, path, _ in COMMANDS},
            _command_modules(),
        ),
    ],
    ids=["probes", "plan-checks", "format-documents", "commands"],
)
def test_registries_cover_every_member(
    registered: set[str], expected: set[str]
) -> None:
    assert registered == expected
