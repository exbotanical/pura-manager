import sys

from music_manager_runtime.processes import ChildRegistry, SubprocessRunner, capture

IMPORT_MAIN = """
import os
import pura_manager.cli.main
print(len(os.listdir("/proc/self/task")))
"""


def test_importing_the_entry_point_starts_no_thread() -> None:
    runner = SubprocessRunner(ChildRegistry())
    result = capture(runner, [sys.executable, "-c", IMPORT_MAIN])
    assert result.stdout.split() == [b"1"]
