from typing import TYPE_CHECKING

from music_manager_runtime.config import (
    deep_merge,
    describe_invalid,
    packaged_toml,
    read_toml,
)
from music_manager_runtime.errors import ConfigError
from pydantic import ValidationError

from pura_manager.config.model import Settings
from pura_manager.devices.registry import DEVICES, find_device

if TYPE_CHECKING:
    from pathlib import Path

    from music_manager_runtime.config import TomlTable


DEFAULTS_RESOURCE = "defaults.toml"
# How to supply a required key that the defaults leave unset.
HINTS = {"card.uuid": "set [card] uuid; see lsblk -o PATH,UUID"}


def load_settings(path: Path, *, required: bool = True) -> Settings:
    """Load ``path`` over the packaged defaults.

    A missing file raises ``ConfigError`` when ``required``; otherwise the
    defaults alone are validated, and errors still name ``path``.
    """
    defaults = packaged_toml("pura_manager.config", DEFAULTS_RESOURCE)
    user = read_toml(path) if required or path.is_file() else {}
    device = _device_defaults(deep_merge(defaults, user))
    try:
        return Settings.model_validate(deep_merge(deep_merge(defaults, device), user))
    except ValidationError as error:
        raise ConfigError(describe_invalid(str(path), error, HINTS)) from None


def _device_defaults(merged: TomlTable) -> TomlTable:
    """Return the settings that the configured device supplies.

    An unknown model gets the first device's settings, so that validation
    reports only the model.
    """
    section = merged.get("device")
    model = section.get("model") if isinstance(section, dict) else None
    device = find_device(model) if isinstance(model, str) else None
    return (device or DEVICES[0]).config_defaults
