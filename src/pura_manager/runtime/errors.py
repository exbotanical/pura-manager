from enum import IntEnum
from typing import ClassVar


class ExitCode(IntEnum):
    OK = 0
    FAILURE = 1
    USAGE = 2
    INTERRUPTED = 130
    TERMINATED = 143


class PuraManagerError(Exception):
    exit_code: ClassVar[ExitCode] = ExitCode.FAILURE


class UsageError(PuraManagerError):
    exit_code: ClassVar[ExitCode] = ExitCode.USAGE


class ConfigError(PuraManagerError):
    exit_code: ClassVar[ExitCode] = ExitCode.USAGE


class MissingToolError(PuraManagerError):
    exit_code: ClassVar[ExitCode] = ExitCode.USAGE


class LockHeldError(PuraManagerError):
    pass


class RuleError(PuraManagerError):
    """A selection rule is malformed, duplicated, absent, or matches no album."""


class RulesError(PuraManagerError):
    """The rules file cannot be parsed or fails validation."""


class PlaylistError(PuraManagerError):
    pass


class LibrarySchemaError(PuraManagerError):
    """The library database has a schema that opening it would migrate."""


class CardError(PuraManagerError):
    pass


class ManifestError(PuraManagerError):
    pass


class PlanBlockedError(PuraManagerError):
    pass


class InsufficientSpaceError(PuraManagerError):
    pass


class SourceChangedError(PuraManagerError):
    pass


class DeclinedError(PuraManagerError):
    pass


class AbortedError(PuraManagerError):
    exit_code: ClassVar[ExitCode] = ExitCode.INTERRUPTED


class TerminatedError(AbortedError):
    exit_code: ClassVar[ExitCode] = ExitCode.TERMINATED
