from music_manager_runtime.errors import AppError


class RuleError(AppError):
    """A selection rule is malformed, duplicated, absent, or matches no album."""


class RulesError(AppError):
    """The rules file cannot be parsed or fails validation."""


class PlaylistError(AppError):
    pass


class LibrarySchemaError(AppError):
    """The library database has a schema that opening it would migrate."""


class CardError(AppError):
    pass


class ManifestError(AppError):
    pass


class PlanBlockedError(AppError):
    pass


class InsufficientSpaceError(AppError):
    pass


class SourceChangedError(AppError):
    pass


class DeclinedError(AppError):
    pass
