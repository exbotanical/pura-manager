from typing import TYPE_CHECKING

import pytest

from pura_manager.cli.commands.doctor import doctor
from pura_manager.cli.main import main
from pura_manager.runtime.errors import ExitCode

if TYPE_CHECKING:
    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment
    from tests.cli.harness import Environment

MISSING_UUID = "field required (set [card] uuid; see lsblk -o PATH,UUID)"


def test_runs_with_an_invalid_config(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = environment.config.write_text("[card]\nuuid = 'lower-case'\n")
    result = environment.run(capsys, "doctor")
    statuses = {line.split(":")[0] for line in result.out.splitlines()}
    assert (result.code, "fail config" in statuses, "skipped library" in statuses) == (
        ExitCode.FAILURE,
        True,
        True,
    )


def _doctor(ctx: AppContext) -> object:
    return doctor(ctx=ctx)


def test_card_probes_run_against_the_card(card_env: CardEnvironment) -> None:
    result = card_env.run(_doctor)
    lines = result.out.splitlines()
    card_line = next(
        line for line in lines if line.startswith(("ok card", "warn card"))
    )
    assert card_line.startswith("ok card: exFAT UUID 9C33-6BBD: /dev/sda1")


def test_missing_config_names_the_xdg_path_and_the_key(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = capsys.readouterr()
    with pytest.raises(SystemExit) as raised:
        main(["doctor"])
    out = capsys.readouterr().out
    config_line = next(line for line in out.splitlines() if " config: " in line)
    expected = environment.dirs.config_file
    assert (raised.value.code, config_line, ":;" in out) == (
        ExitCode.FAILURE,
        f"fail config: {expected}: card.uuid: {MISSING_UUID}",
        False,
    )


@pytest.mark.parametrize("command", [("select", "list"), ("status",), ("sync",)])
def test_other_commands_print_the_same_form(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    command: tuple[str, ...],
) -> None:
    _ = environment.config.write_text("[resources]\nnice = 19\n")
    result = environment.run(capsys, *command)
    assert (result.code, result.err.splitlines(), ":;" in result.err) == (
        ExitCode.USAGE,
        [f"pura-manager: {environment.config}: card.uuid: {MISSING_UUID}"],
        False,
    )
