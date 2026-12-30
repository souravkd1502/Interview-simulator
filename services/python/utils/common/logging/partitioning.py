"""Resolve relative storage prefixes from redacted LogEvent snapshots.

Call resolve_partition(event, config.partitioning) before writing a batch.
An empty prefix means no partitioning. Never use a prefix for authorization.
"""

import re
from typing import TYPE_CHECKING
from urllib.parse import quote

from .models import LogEvent

if TYPE_CHECKING:
    from .config import PartitionConfig

__all__ = ["resolve_partition"]

_TIME = ("year", "month", "day", "hour")
_METADATA = frozenset(
    {
        "service",
        "environment",
        "module",
        "level",
        "hostname",
        "event_id",
        "organization",
        "partition_key",
        "user_id",
        "session_id",
        "request_id",
        "trace_id",
        "span_id",
    }
)


def _value(event: LogEvent, name: str) -> object:
    if name in _TIME:
        width = 4 if name == "year" else 2
        return str(getattr(event.timestamp, name)).zfill(width)
    if name == "organization":
        return event.context.organization or event.context.partition_key
    if name in _METADATA:
        return getattr(event.context if hasattr(event.context, name) else event, name)
    if name.startswith("attributes."):
        return event.attributes.get(name[len("attributes.") :])
    raise ValueError(
        f"Unknown partition field: {name}. Use attributes.<name> for custom fields."
    )


def _segment(name: str, value: object) -> str:
    # A literal tilde is escaped to distinguish it from the missing marker.
    if value is None or value == "":
        return f"{name}=~"
    if not isinstance(value, (str, int, float, bool)):
        raise TypeError(f"Partition field {name} requires a scalar value")
    encoded = quote(str(value), safe="").replace(".", "%2E").replace("~", "%7E")
    segment = f"{name}={encoded}"
    if len(segment) > 255:
        raise ValueError(f"Partition segment exceeds 255 bytes for {name}")
    return segment


def resolve_partition(event: LogEvent, config: "PartitionConfig") -> str:
    """Return a slash-separated prefix without changing the event.

    Time uses the event's UTC hour. Tenant uses organization with a
    partition_key fallback. Composite follows the configured field order.
    Use attributes.region for a custom scalar attribute named region.
    Missing values produce field=~. Keep encoded segments intact in sinks.
    """
    if not config.enabled:
        return ""
    names: tuple[str, ...]
    if config.strategy == "time":
        names = _TIME
    elif config.strategy == "tenant":
        names = ("organization",)
    elif config.strategy == "composite":
        names = config.fields
    else:
        raise ValueError(f"Unknown partition strategy: {config.strategy}")

    if not names or len(set(names)) != len(names):
        raise ValueError("Partition fields must be nonempty and unique")
    segments = []
    for name in names:
        if not re.fullmatch(r"(?:attributes\.)?[A-Za-z_][A-Za-z0-9_-]*", name):
            raise ValueError(f"Invalid partition field: {name}")
        segments.append(_segment(name, _value(event, name)))
    return "/".join(segments)
