from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from platformdirs import PlatformDirs

if TYPE_CHECKING:
    from pathlib import Path

APP_NAME = "pura-manager"


@dataclass(frozen=True, slots=True)
class AppDirs:
    config: Path
    data: Path
    cache: Path
    state: Path
    log: Path

    @classmethod
    def from_platformdirs(cls) -> Self:
        dirs = PlatformDirs(APP_NAME, appauthor=False)
        return cls(
            config=dirs.user_config_path,
            data=dirs.user_data_path,
            cache=dirs.user_cache_path,
            state=dirs.user_state_path,
            log=dirs.user_log_path,
        )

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
