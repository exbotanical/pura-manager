from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Finding:
    """A problem with the plan; a blocking one stops sync before any write."""

    check: str
    path: str
    detail: str
    blocking: bool = True

    def render(self) -> str:
        level = "error" if self.blocking else "warning"
        return f"{level}: {self.check}: {self.path}: {self.detail}"
