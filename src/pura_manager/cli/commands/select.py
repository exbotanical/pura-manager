from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import App, Parameter
from music_manager_runtime.config import FrozenModel

from pura_manager.cli.context import AppContext
from pura_manager.cli.render import album_line, totals_line
from pura_manager.selection.rules import rule_from_specifiers
from pura_manager.selection.service import SelectionService

if TYPE_CHECKING:
    from collections.abc import Callable

    from pura_manager.selection.rules import Rule
    from pura_manager.selection.service import SelectionChange

app = App(
    name="select", help="Edit and list the rules that select albums for the card."
)

PAST_TENSE = {"add": "added", "remove": "removed"}


class RuleOptions(FrozenModel):
    """The options that describe one rule.

    Attributes
    ----------
    artist
        Albums whose album artist is exactly this name.
    album
        Albums with exactly this title; with --artist, by that artist.
    path
        Albums with an item in this directory or below it.
    query
        Albums that this beets query matches.
    exclude
        Remove the matched albums from the selection.

    """

    artist: Annotated[str | None, Parameter(negative=())] = None
    album: Annotated[str | None, Parameter(negative=())] = None
    path: Annotated[Path | None, Parameter(negative=())] = None
    query: Annotated[str | None, Parameter(negative=())] = None
    exclude: Annotated[bool, Parameter(negative=())] = False

    def rule(self) -> Rule:
        return rule_from_specifiers(
            artist=self.artist,
            album=self.album,
            path=self.path,
            query=self.query,
            exclude=self.exclude,
        )


NO_OPTIONS = RuleOptions()

type Options = Annotated[RuleOptions, Parameter(name="*")]
type DryRun = Annotated[bool, Parameter(negative=())]
type Context = Annotated[AppContext, Parameter(parse=False)]


@app.command
def add(
    *, options: Options = NO_OPTIONS, dry_run: DryRun = False, ctx: Context
) -> None:
    """Add a rule and print the albums it matches.

    Parameters
    ----------
    options
        The rule.
    dry_run
        Print the result and change nothing.
    ctx
        The services of this invocation.

    """
    rule = options.rule()
    _change(ctx, dry_run=dry_run, preview=lambda service: service.preview_add(rule))


@app.command
def remove(
    *, options: Options = NO_OPTIONS, dry_run: DryRun = False, ctx: Context
) -> None:
    """Remove the rule that these options describe.

    Parameters
    ----------
    options
        The rule, given as to select add.
    dry_run
        Print the result and change nothing.
    ctx
        The services of this invocation.

    """
    rule = options.rule()
    _change(ctx, dry_run=dry_run, preview=lambda service: service.preview_remove(rule))


@app.command(name="list")
def list_rules(*, ctx: Context) -> None:
    """Print each rule with the albums it matches, and the selection totals.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    service = SelectionService(ctx.library, ctx.rules)
    for matches in service.rules():
        ctx.emit(matches.rule.describe())
        if not matches.albums:
            ctx.emit("  (matches no album)")
        for matched in matches.albums:
            ctx.emit(f"  {album_line(matched, service.album_size(matched))}")
        ctx.emit(f"  {totals_line('rule', matches.totals)}")
    ctx.emit(totals_line("selection", service.totals(service.selected_albums())))


def _change(
    ctx: AppContext,
    *,
    dry_run: bool,
    preview: Callable[[SelectionService], SelectionChange],
) -> None:
    service = SelectionService(ctx.library, ctx.rules)
    if dry_run:
        _report(ctx, service, preview(service), applied=False)
        return
    with ctx.card_lock(shared=False):
        change = preview(service)
        service.apply(change)
    _report(ctx, service, change, applied=True)


def _report(
    ctx: AppContext,
    service: SelectionService,
    change: SelectionChange,
    *,
    applied: bool,
) -> None:
    for matched in change.matched:
        ctx.emit(album_line(matched, service.album_size(matched)))
    ctx.emit(totals_line("rule", change.rule_totals))
    ctx.emit(totals_line("selection", change.selection_totals))
    verb = PAST_TENSE[change.kind] if applied else f"would {change.kind}"
    ctx.emit(f"{verb} rule: {change.rule.describe()}")
