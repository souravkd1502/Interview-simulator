"""Process-local logging facade. Configure once per worker before serving requests."""

import atexit
import logging
from collections.abc import Mapping, MutableMapping
from functools import lru_cache
from pathlib import Path
from threading import RLock
from typing import Any

from .config import LoggingConfig, load_config
from .dispatcher import Dispatcher
from .models import LogEvent

_lock = RLock()
_active: Dispatcher | None = None
_retiring: list[Dispatcher] = []


def configure(
    source: LoggingConfig | str | Path | Mapping[str, object] | None = None,
    **settings: object,
) -> Dispatcher:
    """Accept a LoggingConfig, file path, mapping, or top-level keyword settings.

    Reusing identical settings keeps the dispatcher. Changing settings drains
    the previous dispatcher. Use shutdown() rather than closing the result.
    """
    global _active
    if source is not None and settings:
        raise TypeError("Pass either a configuration source or keyword settings")
    config = (
        source if isinstance(source, LoggingConfig) else load_config(settings or source)
    )
    with _lock:
        if _active is not None and _active.config == config:
            return _active
        if _active is not None or _retiring:
            shutdown()
        _active = Dispatcher(config)
        return _active


def flush(timeout: float = 30) -> None:
    """Wait for queued delivery attempts without starting a dispatcher."""
    with _lock:
        dispatcher = _active
    if dispatcher is not None:
        dispatcher.flush(timeout)


def shutdown(timeout: float = 30) -> None:
    """Drain and close the dispatcher. A subsequent log starts default logging."""
    global _active
    with _lock:
        if _active is not None:
            _retiring.append(_active)
            _active = None
        while _retiring:
            _retiring[0].close(timeout)
            _retiring.pop(0)


class _DispatchHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        with _lock:
            dispatcher = _active or configure()
            event = LogEvent.from_record(
                record,
                dispatcher.config,
                attributes=getattr(record, "sdk_attributes", {}),
            )
            dispatcher.emit(event)


class _ModuleLogger(logging.LoggerAdapter[logging.Logger]):
    """Keep logging control arguments separate from user event fields."""

    def isEnabledFor(self, level: int) -> bool:
        if not self.logger.isEnabledFor(level):
            return False
        with _lock:
            if _active is None:
                return level >= logging.INFO
            config = _active.config
            return any(
                sink.enabled
                and level >= logging.getLevelName(sink.level or config.level)
                for sink in vars(config.sinks).values()
            )

    def process(
        self, msg: Any, kwargs: MutableMapping[str, Any]
    ) -> tuple[Any, MutableMapping[str, Any]]:
        attributes = dict(kwargs.pop("extra", None) or {})
        for key in tuple(kwargs):
            if key not in ("exc_info", "stack_info", "stacklevel"):
                attributes[key] = kwargs.pop(key)
        kwargs["extra"] = {"sdk_attributes": attributes}
        return msg, kwargs


@lru_cache(maxsize=512)
def get_logger(name: str) -> _ModuleLogger:
    """Get a module logger without configuring the root logger or starting workers.

    Example: get_logger(__name__).info("Order submitted", order_id=42)
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("A nonempty logger name is required")
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    logger.addHandler(_DispatchHandler())
    return _ModuleLogger(logger, {})


atexit.register(shutdown)
