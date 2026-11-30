import logging
import sys
import time
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import CycloptsError, Parameter
from music_manager_runtime.errors import AppError, ConfigError
from music_manager_runtime.logs import LoggingSession, RedactingFilter
from music_manager_runtime.priority import lower_priority
from music_manager_runtime.processes import ChildRegistry, SubprocessRunner
from music_manager_runtime.signals import ShutdownController
from rich.console import Console

from pura_manager.cli.app import app
from pura_manager.cli.context import AppContext, write_notice
from pura_manager.cli.exit_codes import EXIT_CODES, ExitCode
from pura_manager.config.loader import load_settings
from pura_manager.dirs import APP_NAME, PuraManagerDirs

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from contextlib import AbstractContextManager

    from pura_manager.config.model import Settings

log = logging.getLogger(__name__)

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
        return invoke(
            lambda: command(*bound.args, **bound.kwargs, **injected),  # pyright: ignore[reportAny]
            tokens,
            context,
        )


def main(argv: Sequence[str] | None = None) -> None:
    # cyclopts exits with the ExitCode that ``launch`` returns.
    try:
        app.meta(
            sys.argv[1:] if argv is None else argv,
            exit_on_error=False,
            result_action="sys_exit",
        )
    except CycloptsError:
        sys.exit(ExitCode.USAGE)
    except AppError as error:
        write_notice(Console(stderr=True, soft_wrap=True), str(error))
        sys.exit(EXIT_CODES.code_for(error))


def shutdown_controller(notices: Console) -> ShutdownController:
    shutdown = ShutdownController(partial(write_notice, notices))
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


def invoke(
    command: Callable[[], object], tokens: Sequence[str], context: AppContext
) -> int:
    started = time.monotonic()
    log.info("start %s", list(tokens))
    code: int
    try:
        result = command()
        code = result if isinstance(result, ExitCode) else ExitCode.OK
        if code == ExitCode.OK and (stopped := context.shutdown.stop_error()):
            code = EXIT_CODES.code_for(stopped)
    except AppError as error:
        context.notify(str(error))
        code = EXIT_CODES.code_for(error)
    except OSError as error:
        context.notify(str(error))
        code = ExitCode.FAILURE
    except Exception as error:
        log.exception("unexpected error")
        name = type(error).__name__
        context.notify(
            f"unexpected {name}; its traceback is in {context.dirs.log_file}"
        )
        code = ExitCode.FAILURE
    log.info("exit %d after %.3f s", code, time.monotonic() - started)
    return code
