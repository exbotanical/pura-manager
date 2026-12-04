from music_manager_runtime.cli import CommandEntry, command_app

from pura_manager.dirs import APP_NAME

# (name, import path, help): each command module is imported only when it runs.
COMMANDS: tuple[CommandEntry, ...] = (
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
    (
        "completion",
        "pura_manager.cli.commands.completion:app",
        "Print the bash completion script.",
    ),
)

app = command_app(
    APP_NAME,
    "Copies music from a beets library onto a music player's microSD card.",
    COMMANDS,
)
