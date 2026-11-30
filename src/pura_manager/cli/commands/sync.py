from typing import TYPE_CHECKING, Annotated

from cyclopts import App, Parameter
from music_manager_runtime.priority import worker_count

from pura_manager.card.writer import CardWriter
from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.cli.render import (
    plan_header,
    safe_to_eject,
    sync_question,
    sync_summary,
)
from pura_manager.devices.registry import device_for
from pura_manager.errors import PlanBlockedError
from pura_manager.sync.executor import (
    CardServices,
    SyncExecutor,
    TransformServices,
)
from pura_manager.sync.session import PreparedSync, prepare_sync
from pura_manager.transform.stage import Stager

if TYPE_CHECKING:
    from pathlib import Path

app = App(name="sync", help="Copy the wanted files to the card.")


@app.default
def sync(
    *,
    dry_run: Annotated[bool, Parameter(negative=())] = False,
    ctx: Annotated[AppContext, Parameter(parse=False)],
) -> ExitCode:
    """Print the plan, ask, then delete, copy, and write playlists on the card.

    Parameters
    ----------
    dry_run
        Print the plan and change nothing.
    ctx
        The services of this invocation.

    """
    card = ctx.locate_card()
    if not dry_run:
        _ = ctx.resources.enter_context(ctx.card_lock(shared=False))
    prepared = prepare_sync(ctx.sync_inputs(card))
    if blocking := prepared.plan.blocking:
        for finding in blocking:
            ctx.emit(finding.render())
        message = f"{len(blocking)} problems block the sync; nothing written"
        raise PlanBlockedError(message)
    for line in (*plan_header(card, prepared), *prepared.plan.describe()):
        ctx.emit(line)
    if dry_run:
        return ExitCode.OK
    if prepared.empty:
        ctx.emit("the card is up to date")
        return ExitCode.OK
    if not ctx.confirm(sync_question(card, prepared.plan)):
        ctx.emit("nothing written")
        return ExitCode.FAILURE
    report = _executor(ctx, card.mount, prepared).run(prepared.plan, prepared.recovery)
    for line in sync_summary(report, device_for(ctx.settings.device.model)):
        ctx.emit(line)
    ctx.emit(safe_to_eject(card.mount))
    return ExitCode.FAILURE if report.skipped else ExitCode.OK


def _executor(ctx: AppContext, mount: Path, prepared: PreparedSync) -> SyncExecutor:
    settings = ctx.settings
    chunk = settings.card.write_chunk_bytes
    progress = ctx.progress()
    writer = CardWriter(mount, prepared.store, ctx.shutdown, progress, chunk)
    stager = Stager(ctx.dirs.staging(settings.card.uuid), chunk)
    return SyncExecutor(
        CardServices(
            mount, prepared.store, writer, stager, lambda: ctx.sync_mount(mount)
        ),
        TransformServices(
            settings,
            prepared.policy,
            prepared.version,
            worker_count(settings.resources),
        ),
        ctx.shutdown,
        progress,
    )
