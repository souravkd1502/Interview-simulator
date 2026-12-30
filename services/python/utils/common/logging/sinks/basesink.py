"""Synchronous sink contract. The dispatcher owns scheduling and retries."""

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterable
from contextlib import ExitStack
from typing import Self

from ..config import LoggingConfig, SinkConfig
from ..models import LogEvent
from ..redaction import redact_event


class BaseSink(ABC):
    """Implement _write for a new destination. Register owned resources with _stack.

    Use one worker per instance. Injected clients remain caller-owned.
    """

    def __init__(self, config: LoggingConfig, settings: SinkConfig | None = None):
        self.config = config
        self.settings = settings or SinkConfig(enabled=True)
        self._level = logging.getLevelName(self.settings.level or config.level)
        self._closed = False
        self._stack = ExitStack()

    def emit(self, event: LogEvent) -> None:
        self.emit_batch([event])

    def emit_batch(self, events: Iterable[LogEvent]) -> None:
        if self._closed:
            raise RuntimeError("Sink is closed")
        if not self.settings.enabled:
            return
        batch = [
            redact_event(e, self.config.redaction)
            for e in events
            if logging.getLevelName(e.level) >= self._level
        ]
        if batch:
            self._write(batch)

    @abstractmethod
    def _write(self, events: list[LogEvent]) -> None:
        """Deliver a nonempty filtered batch. Propagate delivery failures."""

    def flush(self) -> None:
        """Override for buffered outputs."""

    def close(self) -> None:
        if not self._closed:
            try:
                self.flush()
            finally:
                self._closed = True
                self._stack.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
