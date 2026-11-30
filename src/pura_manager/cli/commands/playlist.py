from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import App, Parameter

from pura_manager.cli.context import AppContext
from pura_manager.cli.render import plural
from pura_manager.playlists.loader import load_playlists
from pura_manager.playlists.resolve import PlaylistResolver
from pura_manager.runtime.errors import ExitCode

if TYPE_CHECKING:
    from pura_manager.playlists.resolve import Resolution

app = App(name="playlist", help="Check and list the playlist files.")

CANDIDATES_SHOWN = 5

type Context = Annotated[AppContext, Parameter(parse=False)]


@app.command
def check(files: list[Path] | None = None, /, *, ctx: Context) -> ExitCode:
    """Resolve every entry and print each that matches no item or several.

    Parameters
    ----------
    files
        Playlist files; defaults to every file in the playlist directory.
    ctx
        The services of this invocation.

    """
    resolver = PlaylistResolver(ctx.library)
    failed = False
    for loaded in load_playlists(ctx.playlist_dir, files or ()):
        if loaded.playlist is None:
            ctx.emit(f"{loaded.path}: invalid: {loaded.error}")
            failed = True
            continue
        for number, resolution in enumerate(
            resolver.resolve_playlist(loaded.playlist), start=1
        ):
            if resolution.item is None:
                failed = True
                _report(ctx, f"{loaded.path}: track {number}", resolution)
    return ExitCode.FAILURE if failed else ExitCode.OK


@app.command(name="list")
def list_playlists(*, ctx: Context) -> None:
    """Print each playlist with its track count and resolution status.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    resolver = PlaylistResolver(ctx.library)
    for loaded in load_playlists(ctx.playlist_dir):
        if loaded.playlist is None:
            ctx.emit(f"{loaded.path.stem}  {loaded.path}  invalid: {loaded.error}")
            continue
        resolutions = resolver.resolve_playlist(loaded.playlist)
        resolved = sum(1 for resolution in resolutions if resolution.item)
        unresolved = len(resolutions) - resolved
        status = f"{unresolved} unresolved" if unresolved else "ok"
        counts = f"{plural(len(resolutions), 'track')}  {resolved} resolved"
        ctx.emit(f"{loaded.playlist.name}  {loaded.path}  {counts}  {status}")


def _report(ctx: AppContext, where: str, resolution: Resolution) -> None:
    entry = resolution.entry.describe()
    if resolution.error is not None:
        ctx.emit(f"{where}: {entry}: {resolution.error}")
        return
    if not resolution.items:
        ctx.emit(f"{where}: no item matches {entry}")
        return
    ctx.emit(f"{where}: {len(resolution.items)} items match {entry}")
    for item in resolution.items[:CANDIDATES_SHOWN]:
        ctx.emit(f"  {item.artist} - {item.album} - {item.title} ({item.path})")
