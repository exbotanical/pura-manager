from importlib.metadata import version
from typing import Annotated

from cyclopts import App, Parameter
from music_manager_runtime.dependencies import inspect_programs

from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.doctor.probes import PROBES, DoctorFacts
from pura_manager.tools import PROGRAMS

app = App(name="doctor", help="Check the config, tools, library, locks, and card.")


@app.default
def doctor(*, ctx: Annotated[AppContext, Parameter(parse=False)]) -> ExitCode:
    """Run every probe and print one line per probe.

    Parameters
    ----------
    ctx
        The services of this invocation.

    """
    facts = DoctorFacts(
        loaded=ctx.loaded,
        dirs=ctx.dirs,
        dependencies=inspect_programs(PROGRAMS, ctx.runner),
        version_of=version,
        locate=ctx.locate_card,
        lstat=ctx.lstat,
    )
    failed = False
    for probe in PROBES:
        result = probe().run(facts)
        failed = failed or result.status == "fail"
        ctx.emit(f"{result.status} {probe.name}: {result.detail}")
    return ExitCode.FAILURE if failed else ExitCode.OK
