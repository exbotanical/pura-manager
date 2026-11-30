from typing import TYPE_CHECKING

import pytest

from pura_manager.runtime.errors import ExitCode

if TYPE_CHECKING:
    from tests.cli.harness import Environment


@pytest.mark.parametrize(
    "arguments",
    [
        ("select", "add", "--bogus"),
        ("select", "add"),
        ("select", "add", "--artist", "A", "--path", "/music"),
        ("--bogus", "select", "list"),
        ("nonexistent",),
    ],
)
def test_usage_errors_exit_2(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
) -> None:
    assert environment.run(capsys, *arguments).code == ExitCode.USAGE


def test_invalid_config_exits_2(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = environment.config.write_text("[card]\nuuid = 'lower-case'\n")
    assert environment.run(capsys, "select", "list").code == ExitCode.USAGE
