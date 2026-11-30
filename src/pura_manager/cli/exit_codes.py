from enum import IntEnum

from cyclopts import CycloptsError
from music_manager_runtime.cli import ExitCodes
from music_manager_runtime.errors import (
    AbortedError,
    AppError,
    ConfigError,
    MissingToolError,
    TerminatedError,
    UsageError,
)


class ExitCode(IntEnum):
    OK = 0
    FAILURE = 1
    USAGE = 2
    INTERRUPTED = 130
    TERMINATED = 143


EXIT_CODES = ExitCodes(
    ok=ExitCode.OK,
    unexpected=ExitCode.FAILURE,
    errors={
        AppError: ExitCode.FAILURE,
        OSError: ExitCode.FAILURE,
        UsageError: ExitCode.USAGE,
        ConfigError: ExitCode.USAGE,
        MissingToolError: ExitCode.USAGE,
        CycloptsError: ExitCode.USAGE,
        KeyboardInterrupt: ExitCode.INTERRUPTED,
        AbortedError: ExitCode.INTERRUPTED,
        TerminatedError: ExitCode.TERMINATED,
    },
)
