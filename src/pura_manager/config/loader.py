import tomllib
from importlib.resources import files
from typing import TYPE_CHECKING

from music_manager_runtime.errors import ConfigError
from pydantic import TypeAdapter, ValidationError

from pura_manager.config.model import Settings
from pura_manager.config.toml import TomlTable
from pura_manager.devices.registry import DEVICES, find_device

if TYPE_CHECKING:
    from pathlib import Path


_TOML_TABLE = TypeAdapter[TomlTable](TomlTable)
DEFAULTS_RESOURCE = "defaults.toml"
MISSING = "missing"
# How to supply a required key that the defaults leave unset.
HINTS = {"card.uuid": "set [card] uuid; see lsblk -o PATH,UUID"}


def load_settings(path: Path, *, required: bool = True) -> Settings:
    """Load ``path`` over the packaged defaults.

    A missing file raises ``ConfigError`` when ``required``; otherwise the
    defaults alone are validated, and errors still name ``path``.
    """
    defaults = _parse(
        files("pura_manager.config").joinpath(DEFAULTS_RESOURCE).read_text(),
        DEFAULTS_RESOURCE,
    )
    user = _read(path) if required or path.is_file() else {}
    device = _device_defaults(deep_merge(defaults, user))
    try:
        return Settings.model_validate(deep_merge(deep_merge(defaults, device), user))
    except ValidationError as error:
        raise ConfigError(describe_invalid(str(path), error)) from None


def deep_merge(base: TomlTable, override: TomlTable) -> TomlTable:
    merged = dict(base)
    for key, value in override.items():
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            merged[key] = deep_merge(current, value)
        else:
            merged[key] = value
    return merged


def describe_invalid(source: str, error: ValidationError) -> str:
    """Return one ``source: key: problem`` line per validation error."""
    lines: list[str] = []
    for detail in error.errors(include_input=False, include_url=False):
        key = ".".join(str(part) for part in detail["loc"])
        message = detail["msg"]
        problem = message[:1].lower() + message[1:]
        if detail["type"] == MISSING and (hint := HINTS.get(key)):
            problem = f"{problem} ({hint})"
        lines.append(f"{source}: {key}: {problem}")
    return "\n".join(lines)


def _device_defaults(merged: TomlTable) -> TomlTable:
    """Return the settings that the configured device supplies.

    An unknown model gets the first device's settings, so that validation
    reports only the model.
    """
    section = merged.get("device")
    model = section.get("model") if isinstance(section, dict) else None
    device = find_device(model) if isinstance(model, str) else None
    return (device or DEVICES[0]).config_defaults


def _read(path: Path) -> TomlTable:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        message = f"{path}: {error.strerror}"
        raise ConfigError(message) from None
    return _parse(text, str(path))


def _parse(text: str, source: str) -> TomlTable:
    try:
        return _TOML_TABLE.validate_python(tomllib.loads(text))
    except tomllib.TOMLDecodeError as error:
        message = f"{source}: {error}"
        raise ConfigError(message) from None
