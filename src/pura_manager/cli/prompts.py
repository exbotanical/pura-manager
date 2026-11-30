from typing import TYPE_CHECKING

from rich.prompt import Confirm

if TYPE_CHECKING:
    from rich.console import Console


def confirm(console: Console, question: str) -> bool:
    """Ask ``question`` and return the answer; no answer counts as no."""
    try:
        return Confirm.ask(question, default=False, console=console)
    except EOFError:
        return False
