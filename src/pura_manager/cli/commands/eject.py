import os
from typing import Annotated

from cyclopts import App, Parameter

from pura_manager.card.eject import Ejector
from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.tools import UDISKSCTL

app = App(name="eject", help="Write back, unmount, and power off the card.")


@app.default
def eject(*, ctx: Annotated[AppContext, Parameter(parse=False)]) -> ExitCode:
    """Wait for writeback to finish, then unmount and power off the card.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    card = ctx.locate_card()
    tools = ctx.tools(UDISKSCTL)
    _ = ctx.resources.enter_context(ctx.card_lock(shared=False))
    ejector = Ejector(ctx.runner, tools, os.environ, ctx.read_stat)
    result = ejector.eject(card, ctx.sync_mount)
    for line in result.lines:
        ctx.emit(line)
    return ExitCode.OK if result.unmounted else ExitCode.FAILURE
