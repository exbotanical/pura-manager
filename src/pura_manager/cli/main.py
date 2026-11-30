import sys
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import Parameter
from music_manager_runtime.cli import Invoker, run_meta, write_notice
from music_manager_runtime.errors import ConfigError
from music_manager_runtime.logs import LoggingSession, RedactingFilter
from music_manager_runtime.priority import lower_priority
from music_manager_runtime.processes import ChildRegistry, SubprocessRunner
from music_manager_runtime.signals import ShutdownController
from rich.console import Console

from pura_manager.cli.app import app
from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import EXIT_CODES
from pura_manager.config.loader import load_settings
from pura_manager.dirs import APP_NAME, PuraManagerDirs

if TYPE_CHECKING:
    from collections.abc import Sequence
    from contextlib import AbstractContextManager

    from pura_manager.config.model import Settings

CONTEXT_PARAMETER = "ctx"
DRAIN_NOTICE = "finishing the current file; press Ctrl+C again to abort"


@app.meta.default
def launch(
    *tokens: Annotated[str, Parameter(show=False, allow_leading_hyphen=True)],
    config: Path | None = None,
    verbose: Annotated[bool, Parameter(name=["--verbose", "-v"], negative=())] = False,
    quiet: Annotated[bool, Parameter(name=["--quiet", "-q"], negative=())] = False,
) -> int:
    """Run a command with the global options.

    Parameters
    ----------
    tokens
        The command and its arguments.
    config
        The configuration file; defaults to config.toml in the XDG config directory.
    verbose
        Print a line for each file written.
    quiet
        Print no progress or heartbeat lines.

    """
    dirs = PuraManagerDirs.for_app(APP_NAME)
    loaded = _load(config, dirs)
    if not isinstance(loaded, ConfigError):
        lower_priority(loaded.resources)
    command, bound, ignored = app.parse_args(tokens, exit_on_error=False)
    notices = Console(stderr=True, soft_wrap=True)
    shutdown = shutdown_controller(notices)
    children = ChildRegistry()
    shutdown.on_abort(children.terminate_all)
    context = AppContext(
        loaded=loaded,
        dirs=dirs,
        runner=SubprocessRunner(children),
        shutdown=shutdown,
        verbose=verbose,
        quiet=quiet,
        notices=notices,
    )
    with context.shutdown.installed(), _logging(loaded, dirs), context:
        injected = {CONTEXT_PARAMETER: context} if CONTEXT_PARAMETER in ignored else {}
        return invoker(context).invoke(
            lambda: command(*bound.args, **bound.kwargs, **injected),  # pyright: ignore[reportAny]
            tokens,
        )


def main(argv: Sequence[str] | None = None) -> None:
    notices = Console(stderr=True, soft_wrap=True)
    arguments = sys.argv[1:] if argv is None else argv
    sys.exit(
        run_meta(app, arguments, codes=EXIT_CODES, notices=notices, prefix=APP_NAME)
    )


def invoker(context: AppContext) -> Invoker:
    return Invoker(EXIT_CODES, context.notify, context.dirs.log_file, context.shutdown)


def shutdown_controller(notices: Console) -> ShutdownController:
    shutdown = ShutdownController(partial(write_notice, notices, APP_NAME))
    shutdown.drain_notice = DRAIN_NOTICE
    return shutdown


def _load(config: Path | None, dirs: PuraManagerDirs) -> Settings | ConfigError:
    """Return the settings, or the error that ``doctor`` reports."""
    try:
        if config is not None:
            return load_settings(config)
        return load_settings(dirs.config_file, required=False)
    except ConfigError as error:
        return error


def _logging(
    loaded: Settings | ConfigError, dirs: PuraManagerDirs
) -> AbstractContextManager[object]:
    if isinstance(loaded, ConfigError):
        return nullcontext()
    return LoggingSession(loaded.logging, dirs.log_file, RedactingFilter())
