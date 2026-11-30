from typing import TYPE_CHECKING

import tomlkit
from pydantic import TypeAdapter, ValidationError
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import AoT

from pura_manager.config.loader import describe_invalid
from pura_manager.runtime.errors import RulesError
from pura_manager.runtime.fs import atomic_write
from pura_manager.selection.rules import Rule, RulesFile

if TYPE_CHECKING:
    from pathlib import Path

    from tomlkit import TOMLDocument

RULES_KEY = "rule"
SCHEMA_KEY = "schema"
HEADER = (
    "Albums to copy to the card. Each [[rule]] selects albums; a rule with"
    " exclude = true removes the albums it selects."
)
_RULE = TypeAdapter[Rule](Rule)


class RuleStore:
    """The rules file: TOML that a person may edit, so edits keep its comments."""

    def __init__(self, path: Path) -> None:
        self.path: Path = path

    def load(self) -> RulesFile:
        if not self.path.exists():
            return RulesFile.model_validate({SCHEMA_KEY: 1})
        return self._validate(self._parse())

    def add(self, rule: Rule) -> None:
        document = self._parse() if self.path.exists() else _new_document()
        _ = self._validate(document)
        rules = self._rules(document)
        rules.insert(len(rules), rule.model_dump(mode="json", exclude_none=True))
        self._save(document)

    def remove(self, rule: Rule) -> int:
        """Remove every rule equal to ``rule`` and return how many there were."""
        if not self.path.exists():
            return 0
        document = self._parse()
        _ = self._validate(document)
        rules = self._rules(document)
        matching = [
            index
            for index, table in enumerate(rules.body)
            if _RULE.validate_python(table.unwrap()) == rule
        ]
        for index in reversed(matching):
            del rules[index]
        if matching:
            self._save(document)
        return len(matching)

    def _parse(self) -> TOMLDocument:
        try:
            return tomlkit.parse(self.path.read_text(encoding="utf-8"))
        except TOMLKitError as error:
            message = f"{self.path}: {error}"
            raise RulesError(message) from None

    def _validate(self, document: TOMLDocument) -> RulesFile:
        try:
            return RulesFile.model_validate(document.unwrap())
        except ValidationError as error:
            raise RulesError(describe_invalid(str(self.path), error)) from None

    def _rules(self, document: TOMLDocument) -> AoT:
        if RULES_KEY not in document:
            _ = document.append(RULES_KEY, tomlkit.aot())
        rules = document.item(RULES_KEY)
        if not isinstance(rules, AoT):
            message = f"{self.path}: {RULES_KEY} must be an array of tables"
            raise RulesError(message)
        return rules

    def _save(self, document: TOMLDocument) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(self.path, tomlkit.dumps(document).encode())


def _new_document() -> TOMLDocument:
    document = tomlkit.document()
    _ = document.add(tomlkit.comment(HEADER))
    _ = document.add(SCHEMA_KEY, 1)
    return document
