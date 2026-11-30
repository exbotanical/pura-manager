import logging
from typing import TYPE_CHECKING

from pura_manager.config.model import LoggingSettings
from pura_manager.runtime.logs import LoggingSession

if TYPE_CHECKING:
    from pathlib import Path


def test_rotates(tmp_path: Path) -> None:
    log_file = tmp_path / "log/pura-manager.log"
    settings = LoggingSettings(level="INFO", max_bytes=200, backup_count=2)
    with LoggingSession(settings, log_file):
        for number in range(20):
            logging.getLogger("pura_manager.test").info("line %d", number)
    assert (log_file.exists(), log_file.with_name("pura-manager.log.1").exists()) == (
        True,
        True,
    )


def test_records_below_the_level_are_dropped(tmp_path: Path) -> None:
    log_file = tmp_path / "pura-manager.log"
    settings = LoggingSettings(level="INFO", max_bytes=10_000, backup_count=1)
    with LoggingSession(settings, log_file):
        logger = logging.getLogger("pura_manager.test")
        logger.debug("debug line")
        logger.info("info line")
    text = log_file.read_text()
    assert ("debug line" in text, "info line" in text) == (False, True)
