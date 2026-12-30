"""Format events for line-oriented sinks. The sink adds the final newline."""

import json
from typing import TYPE_CHECKING

from .models import LogEvent
from .redaction import redact_event

if TYPE_CHECKING:
    from .config import LoggingConfig

__all__ = ["format_event"]


def _compact(value: object) -> str:
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)


def _text(event: LogEvent, data: dict[str, object]) -> str:
    source = event.module or event.service
    if event.line is not None:
        source = f"{source}:{event.line}"
    parts = [
        str(data["timestamp"]),
        event.level,
        f"[{event.environment}/{event.service}]",
        source,
        "-",
        event.message,
    ]
    for key, value in vars(event.context).items():
        if value is not None:
            parts.append(f"{key}={_compact(value)}")
    if data["attributes"]:
        parts.append("attributes=" + _compact(data["attributes"]))
    if event.exception:
        error = event.exception
        parts.append(error.stacktrace.rstrip() or f"{error.type}: {error.message}")
    # Keep each event on one physical line, including tracebacks.
    return "".join(
        char if char.isprintable() else ascii(char)[1:-1] for char in " ".join(parts)
    )


def format_event(event: LogEvent, config: "LoggingConfig") -> str:
    """Apply configured redaction even for events constructed directly."""
    if config.format not in ("json", "text"):
        raise ValueError(f"Unsupported logging format: {config.format}")
    safe = redact_event(event, config.redaction)
    data = safe.to_dict()
    if config.format == "json":
        return _compact(data)
    return _text(safe, data)
