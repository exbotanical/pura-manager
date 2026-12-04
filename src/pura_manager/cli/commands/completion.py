from typing import Annotated

from cyclopts import App, Parameter

from pura_manager.cli.app import app as root
from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode

app = App(name="completion", help="Print the bash completion script.")


@app.default
def completion(*, ctx: Annotated[AppContext, Parameter(parse=False)]) -> ExitCode:
    """Print the bash completion script of the commands and their options.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    # S604 flags every call with a shell keyword; this one names the target shell,
    # and no subprocess runs.
    ctx.emit(root.generate_completion(shell="bash"))  # noqa: S604
    return ExitCode.OK
