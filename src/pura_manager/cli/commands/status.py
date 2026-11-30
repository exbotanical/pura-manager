from typing import Annotated

from cyclopts import App, Parameter

from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.cli.render import status_lines
from pura_manager.sync.session import prepare_sync

app = App(name="status", help="Compare the wanted files with the card.")


@app.default
def status(*, ctx: Annotated[AppContext, Parameter(parse=False)]) -> ExitCode:
    """Print what a sync would add, update, and delete, and what blocks it.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    card = ctx.locate_card()
    prepared = prepare_sync(ctx.sync_inputs(card))
    for line in status_lines(prepared, ctx.settings.card.managed_file_warning):
        ctx.emit(line)
    return ExitCode.FAILURE if prepared.plan.blocking else ExitCode.OK
