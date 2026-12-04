import os
from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.processes import ChildRegistry, SubprocessRunner, capture

from pura_manager.cli.app import COMMANDS
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.cli.main import main
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from pathlib import Path

# Prints the candidates that the completion script in $1 offers for the words after it.
COMPLETE = """
source "$1"
COMP_WORDS=(pura-manager "${@:2}")
COMP_CWORD=$(($# - 1))
_pura_manager
printf '%s\\n' "${COMPREPLY[@]}"
"""


@pytest.mark.parametrize(
    ("words", "candidates"),
    [
        (("",), [name for name, _, _ in COMMANDS]),
        (("s",), ["select", "status", "sync"]),
        (("select", ""), ["add", "remove", "list"]),
        (("select", "add", "--a"), ["--artist", "--album"]),
    ],
    ids=["commands", "prefix", "subcommands", "options"],
)
def test_the_completion_script_completes_commands_and_options(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    words: tuple[str, ...],
    candidates: list[str],
) -> None:
    config = tmp_path / "config.toml"
    nice = os.getpriority(os.PRIO_PROCESS, 0)
    resources = f'[resources]\nnice = {nice}\nio_class = "none"\n'
    _ = config.write_text(f'[card]\nuuid = "{CARD_UUID}"\n{resources}')
    with pytest.raises(SystemExit) as raised:
        main(["--config", str(config), "completion"])
    script = tmp_path / "pura-manager"
    _ = script.write_text(capsys.readouterr().out)
    argv = ["bash", "-c", COMPLETE, "bash", str(script), *words]
    completed = capture(SubprocessRunner(ChildRegistry()), argv)
    assert (raised.value.code, completed.stdout.decode().splitlines()) == (
        ExitCode.OK,
        candidates,
    )
