from pathlib import PurePosixPath
from typing import Annotated, Literal

from music_manager_runtime.config import (
    AbsolutePath,
    FrozenModel,
    LoggingSettings,
    OutputSettings,
    ResourceSettings,
)
from pydantic import AfterValidator, Field

from pura_manager.devices.registry import find_device, known_models
from pura_manager.exfat.names import validate_component


def _card_relative(path: str) -> str:
    relative = PurePosixPath(path)
    if not path or relative.is_absolute():
        message = "must be a relative path"
        raise ValueError(message)
    for part in relative.parts:
        if problems := validate_component(part):
            message = f"{part!r} is not a valid exFAT name: {', '.join(problems)}"
            raise ValueError(message)
    return str(relative)


def _genre_template(template: str) -> str:
    try:
        _ = template.format(genre="")
    except KeyError, IndexError, ValueError:
        message = "must contain no field other than {genre}"
        raise ValueError(message) from None
    if "{genre}" not in template:
        message = "must contain {genre}"
        raise ValueError(message)
    return template


def _known_model(model: str) -> str:
    # The registry imports no config module, so this import makes no cycle.
    if find_device(model) is None:
        message = f"unknown model {model!r}; known: {', '.join(known_models())}"
        raise ValueError(message)
    return model


def _nonempty_keys(replace: dict[str, str]) -> dict[str, str]:
    if any(not key for key in replace):
        message = "every key must be at least one character"
        raise ValueError(message)
    return replace


type CardRelativePath = Annotated[str, AfterValidator(_card_relative)]
type CardUuid = Annotated[str, Field(pattern=r"^[0-9A-F]{4}-[0-9A-F]{4}$")]
type FieldType = Literal["int", "float", "bool", "date"]
type Positive = Annotated[int, Field(gt=0)]


class LibrarySettings(FrozenModel):
    database: AbsolutePath
    # Must equal beets' directory, against which the database stores item paths.
    directory: AbsolutePath
    archive_subfolder: Annotated[str, Field(min_length=1)]
    field_types: dict[str, FieldType]
    manager_lock: AbsolutePath


class CardSettings(FrozenModel):
    uuid: CardUuid
    music_root: CardRelativePath
    playlist_dir: CardRelativePath
    protect: tuple[str, ...]
    write_chunk_bytes: Positive
    managed_file_warning: Positive


class PlaylistSettings(FrozenModel):
    source_dir: AbsolutePath | None = None
    genre_min_albums: Positive
    genre_name: Annotated[str, AfterValidator(_genre_template)]


class TransformSettings(FrozenModel):
    art_max_px: Positive
    art_jpeg_quality: Annotated[int, Field(ge=1, le=95)]


class NameSettings(FrozenModel):
    replace: Annotated[dict[str, str], AfterValidator(_nonempty_keys)]


class DeviceSettings(FrozenModel):
    model: Annotated[str, AfterValidator(_known_model)]


class Settings(FrozenModel):
    device: DeviceSettings
    library: LibrarySettings
    card: CardSettings
    playlists: PlaylistSettings
    transform: TransformSettings
    names: NameSettings
    resources: ResourceSettings
    logging: LoggingSettings
    output: OutputSettings
