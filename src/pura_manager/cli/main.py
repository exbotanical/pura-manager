import logging
import sys
import time
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import CycloptsError, Parameter
from rich.console import Console

from pura_manager.cli.app import app
from pura_manager.cli.context import AppContext, write_notice
from pura_manager.config.loader import load_settings
from pura_manager.runtime.dirs import AppDirs
from pura_manager.runtime.errors import ConfigError, ExitCode, PuraManagerError
from pura_manager.runtime.logs import LoggingSession
from pura_manager.runtime.priority import lower_priority
from pura_manager.runtime.processes import SubprocessRunner
from pura_manager.runtime.signals import ShutdownController

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from contextlib import AbstractContextManager

    from pura_manager.config.model import Settings

log = logging.getLogger(__name__)

CONTEXT_PARAMETER = "ctx"


@app.meta.default
def launch(
    *tokens: Annotated[str, Parameter(show=False, allow_leading_hyphen=True)],
    config: Path | None = None,
    verbose: Annotated[bool, Parameter(name=["--verbose", "-v"], negative=())] = False,
    quiet: Annotated[bool, Parameter(name=["--quiet", "-q"], negative=())] = False,
) -> ExitCode:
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
    dirs = AppDirs.from_platformdirs()
    loaded = _load(config, dirs)
    if not isinstance(loaded, ConfigError):
        lower_priority(loaded.resources)
    command, bound, ignored = app.parse_args(tokens, exit_on_error=False)
    notices = Console(stderr=True, soft_wrap=True)
    context = AppContext(
        loaded=loaded,
        dirs=dirs,
        runner=SubprocessRunner(),
        shutdown=ShutdownController(partial(write_notice, notices)),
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
    except PuraManagerError as error:
        write_notice(Console(stderr=True, soft_wrap=True), str(error))
        sys.exit(error.exit_code)


def _load(config: Path | None, dirs: AppDirs) -> Settings | ConfigError:
    """Return the settings, or the error that ``doctor`` reports."""
    try:
        if config is not None:
            return load_settings(config)
        return load_settings(dirs.config_file, required=False)
    except ConfigError as error:
        return error


def _logging(
    loaded: Settings | ConfigError, dirs: AppDirs
) -> AbstractContextManager[object]:
    if isinstance(loaded, ConfigError):
        return nullcontext()
    return LoggingSession(loaded.logging, dirs.log_file)


def invoke(
    command: Callable[[], object], tokens: Sequence[str], context: AppContext
) -> ExitCode:
    started = time.monotonic()
    log.info("start %s", list(tokens))
    try:
        result = command()
        code = result if isinstance(result, ExitCode) else ExitCode.OK
        if code == ExitCode.OK and (signal_code := context.shutdown.exit_code()):
            code = signal_code
    except PuraManagerError as error:
        context.notify(str(error))
        code = error.exit_code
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
