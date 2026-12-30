"""
Immutable events for in-process dispatch. Apply redaction before export.

Attributes accept JSON values with string keys. Routing and credential handling
belong to the dispatcher and sinks. No cloud SDK is needed here.
"""

import json
import logging
import math
import socket
import traceback
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, Any
from uuid import uuid4

if TYPE_CHECKING:
    from .config import LoggingConfig


def _freeze(value: Any, depth: int = 0) -> Any:
    """Snapshot nested attributes before the caller can mutate them."""
    if depth > 64:
        raise ValueError("Circular or excessively nested log attributes")
    if isinstance(value, Mapping):
        result = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("Log attribute keys must be strings")
            result[key] = _freeze(item, depth + 1)
        return MappingProxyType(result)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item, depth + 1) for item in value)
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Log attribute numbers must be finite")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Unsupported log attribute type: {type(value).__name__}")


def _unfreeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _unfreeze(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_unfreeze(item) for item in value]
    return value


@dataclass(frozen=True)
class LogContext:
    """Identifiers scoped to one request or background job."""

    organization: str | None = None
    user_id: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    trace_id: str | None = None
    span_id: str | None = None
    partition_key: str | None = None

    def __post_init__(self) -> None:
        for key, value in vars(self).items():
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{key} must be a nonempty string or None")


@dataclass(frozen=True)
class ExceptionInfo:
    """Rendered exception details without references to live stack frames."""

    type: str
    message: str
    stacktrace: str

    @classmethod
    def from_exception(cls, error: BaseException) -> "ExceptionInfo":
        stack = traceback.format_exception(type(error), error, error.__traceback__)
        return cls(type(error).__name__, str(error), "".join(stack))


@dataclass(frozen=True)
class LogEvent:
    """One event shared across destinations. Context is flattened on export."""

    message: str
    level: str = "INFO"
    service: str = "DefaultService"
    environment: str = "development"
    module: str | None = None
    function: str | None = None
    line: int | None = None
    hostname: str | None = None
    process_id: int | None = None
    context: LogContext = field(default_factory=LogContext)
    attributes: Mapping[str, Any] = field(default_factory=dict)
    exception: ExceptionInfo | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    event_id: str = field(default_factory=lambda: str(uuid4()))
    schema_version: str = field(default="1.0", init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.message, str):
            raise TypeError("message must be a string")
        level = self.level.strip().upper()
        if level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError("Unsupported log level")
        if self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        if not isinstance(self.attributes, Mapping):
            raise TypeError("attributes must be a mapping")
        object.__setattr__(self, "level", level)
        object.__setattr__(self, "timestamp", self.timestamp.astimezone(UTC))
        object.__setattr__(self, "attributes", _freeze(self.attributes))

    @classmethod
    def from_record(
        cls,
        record: logging.LogRecord,
        config: "LoggingConfig",
        *,
        context: LogContext | None = None,
        attributes: Mapping[str, Any] | None = None,
    ) -> "LogEvent":
        """Capture at the producer. Pass approved extra fields explicitly."""
        options = config.context
        error = record.exc_info[1] if record.exc_info else None
        scope = context
        if scope is None and options.auto_capture:
            # Import here because context.py uses this module's LogContext.
            from .context import get_context

            scope = get_context()
        if scope is None:
            scope = LogContext()
        if not options.include_trace_id:
            from dataclasses import replace

            scope = replace(scope, trace_id=None, span_id=None)
        from .redaction import redact_event

        event = cls(
            message=record.getMessage(),
            level=record.levelname,
            service=config.service,
            environment=config.environment,
            module=record.name,
            function=record.funcName,
            line=record.lineno,
            hostname=socket.gethostname() if options.include_hostname else None,
            process_id=record.process if options.include_process_id else None,
            context=scope,
            attributes={} if attributes is None else attributes,
            exception=(
                ExceptionInfo.from_exception(error) if error is not None else None
            ),
            timestamp=datetime.fromtimestamp(record.created, UTC),
        )
        return redact_event(event, config.redaction)

    def to_dict(self) -> dict[str, Any]:
        """
        Return a stable dictionary representation for in-process access. Use to_dict for sinks.

        Returns:
            dict[str, Any]: A dictionary representing the log event.
        """
        data = {f.name: getattr(self, f.name) for f in fields(self)}
        data.update(asdict(data.pop("context")))
        data["timestamp"] = self.timestamp.isoformat().replace("+00:00", "Z")
        data["attributes"] = _unfreeze(self.attributes)
        data["exception"] = asdict(self.exception) if self.exception else None
        return data

    def to_json(self) -> str:
        """
        Return a stable JSON representation for a sink. Use to_json() for in-process access.

        Returns:
            str: A JSON string representing the log event.
        """
        return json.dumps(
            self.to_dict(),
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
            indent=4,
        )
