from typing import Annotated

from cyclopts import App, Parameter

from pura_manager.card.manifest import ManifestStore
from pura_manager.card.verify import verify_files
from pura_manager.cli.context import AppContext
from pura_manager.cli.render import plural
from pura_manager.runtime.errors import ExitCode

app = App(name="verify", help="Re-hash the card files against the manifest.")


@app.default
def verify(*, ctx: Annotated[AppContext, Parameter(parse=False)]) -> ExitCode:
    """Read every managed file and print each that is missing, differs, or pending.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    card = ctx.locate_card()
    _ = ctx.resources.enter_context(ctx.card_lock(shared=True))
    loaded = ManifestStore(card.mount, card.uuid).load()
    pending = sorted({intent.path for intent in loaded.pending})
    files = {
        path: entry
        for path, entry in loaded.manifest.files.items()
        if path not in pending
    }
    mismatches = verify_files(card.mount, files)
    for path in pending:
        ctx.emit(f"pending {path} (interrupted write; run sync to resolve)")
    for mismatch in mismatches:
        ctx.emit(f"{mismatch.kind} {mismatch.path}")
    counts = f"{len(mismatches)} differ; {len(pending)} pending"
    ctx.emit(f"verified {plural(len(files), 'file')}; {counts}")
    return ExitCode.FAILURE if mismatches else ExitCode.OK
