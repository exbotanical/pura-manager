import sys

from pura_manager.runtime.processes import SubprocessRunner

IMPORT_MAIN = """
import os
import pura_manager.cli.main
print(len(os.listdir("/proc/self/task")))
"""


def test_importing_the_entry_point_starts_no_thread() -> None:
    result = SubprocessRunner().run([sys.executable, "-c", IMPORT_MAIN])
    assert result.stdout.split() == [b"1"]
