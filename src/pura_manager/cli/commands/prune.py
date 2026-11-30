from typing import Annotated

from cyclopts import App, Parameter
from music_manager_runtime.progress import ProgressState
from rich.filesize import decimal

from pura_manager.card.manifest import ManifestStore
from pura_manager.card.scan import CardScanner
from pura_manager.card.writer import CardWriter
from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.cli.render import plural
from pura_manager.exfat.upcase import UpcaseTable
from pura_manager.reconcile.prune import build_prune_plan
from pura_manager.sync.recovery import card_sha256, plan_recovery

app = App(
    name="prune-unmanaged", help="Delete the card files the manifest does not track."
)


@app.default
def prune_unmanaged(
    *,
    dry_run: Annotated[bool, Parameter(negative=())] = False,
    ctx: Annotated[AppContext, Parameter(parse=False)],
) -> ExitCode:
    """List the card files the manifest does not track, then delete them after y/N.

    Parameters
    ----------
    dry_run
        Print the list and delete nothing.
    ctx
        The services of this invocation.

    """
    card = ctx.locate_card()
    if not dry_run:
        _ = ctx.resources.enter_context(ctx.card_lock(shared=False))
    table = UpcaseTable.load()
    store = ManifestStore(card.mount, card.uuid)
    loaded = store.load()
    tree = CardScanner(table, ctx.lstat).scan(card.mount)
    recovery = plan_recovery(
        store.files, loaded.pending, tree, card_sha256(card.mount), table
    )
    plan = build_prune_plan(
        tree, recovery.managed, ctx.settings.card.protect, table, card.partition
    )
    for line in plan.describe():
        ctx.emit(line)
    if dry_run or not plan.files:
        return ExitCode.OK
    question = (
        f"delete {plural(len(plan.files), 'unmanaged file')}"
        f" ({decimal(plan.total_bytes)}) on {card.partition}?"
    )
    if not ctx.confirm(question):
        ctx.emit("nothing deleted")
        return ExitCode.FAILURE
    writer = CardWriter(card.mount, store, ctx.shutdown, ProgressState(), 1)
    for path, _ in plan.files:
        writer.remove_unmanaged(path)
    ctx.sync_mount(card.mount)
    ctx.emit(f"deleted {plural(len(plan.files), 'file')}")
    return ExitCode.OK
