import logging
from logging.handlers import QueueHandler, QueueListener
from queue import SimpleQueue
from typing import TYPE_CHECKING, Self

from concurrent_log_handler import ConcurrentRotatingFileHandler

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType

    from pura_manager.config.model import LoggingSettings

FILE_FORMAT = (
    "%(asctime)s %(process)d %(threadName)s %(levelname)s %(name)s: %(message)s"
)


class LoggingSession:
    """Routes records from every thread through one queue to the rotating log file."""

    def __init__(self, settings: LoggingSettings, log_file: Path) -> None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = ConcurrentRotatingFileHandler(
            str(log_file),
            maxBytes=settings.max_bytes,
            backupCount=settings.backup_count,
        )
        file_handler.setFormatter(logging.Formatter(FILE_FORMAT))
        queue: SimpleQueue[logging.LogRecord] = SimpleQueue()
        self._queue_handler: QueueHandler = QueueHandler(queue)
        self._listener: QueueListener = QueueListener(queue, file_handler)
        self._file_handler: ConcurrentRotatingFileHandler = file_handler
        self._level: str = settings.level

    def __enter__(self) -> Self:
        self._listener.start()
        root = logging.getLogger()
        root.setLevel(self._level)
        root.addHandler(self._queue_handler)
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        logging.getLogger().removeHandler(self._queue_handler)
        self._listener.stop()
        self._file_handler.close()
