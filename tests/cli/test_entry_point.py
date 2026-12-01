import sys
from typing import TYPE_CHECKING

from music_manager_runtime.processes import ChildRegistry, SubprocessRunner, capture

from pura_manager.cli.exit_codes import ExitCode
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.cli.harness import Environment

IMPORT_MAIN = """
import os
import pura_manager.cli.main
print(len(os.listdir("/proc/self/task")))
"""
# A process without CAP_SYS_NICE cannot lower its niceness from 19 to the configured 0.
RUN_AT_NICENESS_19 = """
import os, sys
from pura_manager.cli.main import main
os.setpriority(os.PRIO_PROCESS, 0, 19)
main(sys.argv[1:])
"""
NOTICE_PREFIX = "pura-manager: "


def test_importing_the_entry_point_starts_no_thread() -> None:
    runner = SubprocessRunner(ChildRegistry())
    result = capture(runner, [sys.executable, "-c", IMPORT_MAIN])
    assert result.stdout.split() == [b"1"]


def test_a_niceness_below_the_current_one_is_one_notice(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    _ = config.write_text(f'[card]\nuuid = "{CARD_UUID}"\n[resources]\nnice = 0\n')
    argv = [sys.executable, "-c", RUN_AT_NICENESS_19, "--config", str(config), "status"]
    result = capture(SubprocessRunner(ChildRegistry()), argv)
    notices = result.stderr.decode().splitlines()
    assert (
        result.returncode,
        [line.startswith(NOTICE_PREFIX) for line in notices],
        "Traceback" in result.stderr.decode(),
    ) == (ExitCode.USAGE, [True], False)


def test_an_unwritable_log_directory_is_one_notice(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    # A regular file stands where the log directory goes, so creating it fails.
    environment.dirs.log.parent.mkdir(parents=True, exist_ok=True)
    _ = environment.dirs.log.write_text("")
    result = environment.run(capsys, "select", "list")
    assert (
        result.code,
        [line.startswith(NOTICE_PREFIX) for line in result.err.splitlines()],
        "Traceback" in result.err,
    ) == (ExitCode.FAILURE, [True], False)
