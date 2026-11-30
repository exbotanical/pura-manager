from cyclopts import App, Parameter

from pura_manager.runtime.dirs import APP_NAME

# (name, import path, help): each command module is imported only when it runs.
COMMANDS: tuple[tuple[str, str, str], ...] = (
    (
        "select",
        "pura_manager.cli.commands.select:app",
        "Edit and list the rules that select albums for the card.",
    ),
    (
        "playlist",
        "pura_manager.cli.commands.playlist:app",
        "Check and list the playlist files.",
    ),
    (
        "status",
        "pura_manager.cli.commands.status:app",
        "Compare the wanted files with the card.",
    ),
    (
        "sync",
        "pura_manager.cli.commands.sync:app",
        "Copy the wanted files to the card.",
    ),
    (
        "verify",
        "pura_manager.cli.commands.verify:app",
        "Re-hash the card files against the manifest.",
    ),
    (
        "prune-unmanaged",
        "pura_manager.cli.commands.prune:app",
        "Delete the card files the manifest does not track.",
    ),
    (
        "doctor",
        "pura_manager.cli.commands.doctor:app",
        "Check the config, tools, library, locks, and card.",
    ),
    (
        "eject",
        "pura_manager.cli.commands.eject:app",
        "Write back, unmount, and power off the card.",
    ),
)

app = App(
    name=APP_NAME,
    help="Copies music from a beets library onto a music player's microSD card.",
    version_flags=(),
    # Every command inherits this; otherwise cyclopts decodes a value that starts
    # with [ or { as JSON when its parameter is a collection, such as a folder named
    # "[2001] Album" for list[Path].
    default_parameter=Parameter(json_dict=False, json_list=False),
)
for name, import_path, summary in COMMANDS:
    app.command(import_path, name=name, help=summary)
