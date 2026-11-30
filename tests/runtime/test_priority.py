import os
import sys

import psutil
import pytest

from pura_manager.config.model import ResourceSettings
from pura_manager.runtime.priority import worker_count
from pura_manager.runtime.processes import SubprocessRunner

LOWER = """
import os, psutil
from pura_manager.config.model import ResourceSettings
from pura_manager.runtime.priority import lower_priority

lower_priority(ResourceSettings(workers=0, nice=19, io_class="idle"))
print(os.getpriority(os.PRIO_PROCESS, 0), psutil.Process().ionice().ioclass)
"""


def test_lower_priority_sets_nice_19_and_the_idle_io_class() -> None:
    result = SubprocessRunner().run([sys.executable, "-c", LOWER])
    assert result.stdout.split() == [b"19", str(int(psutil.IOPRIO_CLASS_IDLE)).encode()]


@pytest.mark.parametrize(
    ("workers", "expected"),
    [(3, 3), (0, psutil.cpu_count(logical=False) or os.process_cpu_count())],
)
def test_worker_count(workers: int, expected: int) -> None:
    resources = ResourceSettings(workers=workers, nice=19, io_class="idle")
    assert worker_count(resources) == expected


IMPORT_MAIN = """
import os
import pura_manager.cli.main
print(len(os.listdir("/proc/self/task")))
"""


def test_importing_the_entry_point_starts_no_thread() -> None:
    result = SubprocessRunner().run([sys.executable, "-c", IMPORT_MAIN])
    assert result.stdout.split() == [b"1"]
