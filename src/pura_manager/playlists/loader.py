import tomllib
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import ValidationError

from pura_manager.errors import PlaylistError
from pura_manager.playlists.model import PlaylistFile

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

PLAYLIST_GLOB = "*.toml"


@dataclass(frozen=True, slots=True)
class LoadedPlaylist:
    path: Path
    playlist: PlaylistFile | None
    error: str | None


def load_playlists(directory: Path, files: Sequence[Path] = ()) -> list[LoadedPlaylist]:
    """Load ``files``, or every playlist file in ``directory`` when none is given.

    Two valid playlists with the same name raise ``PlaylistError``.
    """
    paths = list(files) or sorted(directory.glob(PLAYLIST_GLOB))
    loaded = [load_playlist(path) for path in paths]
    names = Counter(entry.playlist.name for entry in loaded if entry.playlist)
    if duplicates := sorted(name for name, count in names.items() if count > 1):
        message = f"more than one playlist is named {', '.join(duplicates)}"
        raise PlaylistError(message)
    return loaded


def load_playlist(path: Path) -> LoadedPlaylist:
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
        return LoadedPlaylist(path, PlaylistFile.model_validate(data), None)
    except OSError as error:
        return LoadedPlaylist(path, None, str(error.strerror))
    except UnicodeDecodeError as error:
        problem = f"not UTF-8 text: {error.reason} at byte {error.start}"
        return LoadedPlaylist(path, None, problem)
    except tomllib.TOMLDecodeError as error:
        return LoadedPlaylist(path, None, str(error))
    except ValidationError as error:
        return LoadedPlaylist(path, None, _describe(error))


def _describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in detail['loc'])}: {detail['msg']}"
        for detail in error.errors(include_input=False, include_url=False)
    )
