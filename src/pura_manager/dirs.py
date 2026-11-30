from dataclasses import dataclass
from typing import TYPE_CHECKING

from music_manager_runtime.dirs import AppDirs

if TYPE_CHECKING:
    from pathlib import Path

APP_NAME = "pura-manager"


@dataclass(frozen=True, slots=True)
class PuraManagerDirs(AppDirs):
    @property
    def config_file(self) -> Path:
        return self.config / "config.toml"

    @property
    def rules_file(self) -> Path:
        return self.data / "rules.toml"

    @property
    def playlists_dir(self) -> Path:
        return self.data / "playlists"

    @property
    def log_file(self) -> Path:
        return self.log / f"{APP_NAME}.log"

    def card_lock(self, uuid: str) -> Path:
        return self.state / f"card-{uuid}.lock"

    def staging(self, uuid: str) -> Path:
        return self.cache / "staging" / uuid
