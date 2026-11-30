import sys
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pura_manager.runtime.processes import CompletedCommand, SubprocessRunner

if TYPE_CHECKING:
    from pathlib import Path

FLOCK_HOLDER = """
import sys, time
from pathlib import Path
from pura_manager.runtime.lock import Flock

with Flock(Path(sys.argv[1]), shared=sys.argv[2] == "shared"):
    Path(sys.argv[3]).touch()
    while not Path(sys.argv[4]).exists():
        time.sleep(0.01)
"""

FILELOCK_HOLDER = """
import sys, time
from pathlib import Path
from filelock import FileLock

with FileLock(sys.argv[1], timeout=0):
    Path(sys.argv[3]).touch()
    while not Path(sys.argv[4]).exists():
        time.sleep(0.01)
"""


@dataclass
class Holder:
    """A child process that holds a lock until the test releases it."""

    released: Path
    thread: threading.Thread
    results: list[CompletedCommand]

    def release(self) -> CompletedCommand:
        self.released.touch()
        self.thread.join()
        return self.results[0]


def hold(script: str, lock_file: Path, mode: str, work: Path) -> Holder:
    held = work / f"held-{mode}"
    released = work / f"released-{mode}"
    argv = [
        sys.executable,
        "-c",
        script,
        str(lock_file),
        mode,
        str(held),
        str(released),
    ]
    results: list[CompletedCommand] = []
    thread = threading.Thread(
        target=lambda: results.append(SubprocessRunner().run(argv))
    )
    thread.start()
    while not held.exists() and thread.is_alive():
        _ = threading.Event().wait(0.01)
    return Holder(released, thread, results)
