"""Mask configured fields before dispatch. Never log unlabelled secrets.

Structured fields are matched recursively. In free text a matching key
followed by : or = masks the rest of that line, including multiword values.
This heuristic cannot identify arbitrary secrets or multiline values.
"""

import re
from collections.abc import Mapping
from dataclasses import replace
from functools import lru_cache
from typing import TYPE_CHECKING

from .models import LogEvent

if TYPE_CHECKING:
    from .config import RedactionConfig

MASK = "[REDACTED]"


def _normalize(name: str) -> str:
    return name.casefold().replace("-", "_")


@lru_cache(maxsize=64)
def _pattern(names: frozenset[str]) -> re.Pattern[str]:
    keys = "|".join(re.escape(key).replace("_", "[-_]") for key in sorted(names))
    return re.compile(
        rf"""(?<![\w])(?:{keys})["']?[ \t]*[:=][ \t]*""",
        re.IGNORECASE,
    )


def redact_event(event: LogEvent, config: "RedactionConfig") -> LogEvent:
    """Return a sanitized copy without modifying the caller's event."""
    names = frozenset(_normalize(key) for key in config.fields)
    if not names:
        return event
    pattern = _pattern(names)

    def text(value: str) -> str:
        # A whole-field match takes precedence over inline masking.
        lines = []
        for line in value.splitlines(keepends=True):
            match = pattern.search(line)
            if match:
                suffix = line[len(line.rstrip("\r\n")) :]
                line = line[: match.end()] + MASK + suffix
            lines.append(line)
        return "".join(lines)

    def clean_mapping(data: Mapping[str, object]) -> dict[str, object]:
        return {
            key: MASK if _normalize(key) in names else clean(item)
            for key, item in data.items()
        }

    def clean(value: object) -> object:
        if isinstance(value, Mapping):
            return clean_mapping(value)
        if isinstance(value, (tuple, list)):
            return tuple(clean(item) for item in value)
        return text(value) if isinstance(value, str) else value

    def field(key: str, value: str) -> str:
        return MASK if key in names else text(value)

    context = replace(
        event.context,
        **{
            key: None if value is None else field(key, value)
            for key, value in vars(event.context).items()
        },
    )
    error = event.exception
    if error is not None:
        error = replace(
            error,
            message=field("message", error.message),
            stacktrace=field("stacktrace", error.stacktrace),
        )
        if "exception" in names or "message" in names:
            error = replace(error, message=MASK, stacktrace=MASK)
    return replace(
        event,
        message=field("message", event.message),
        context=context,
        attributes={} if "attributes" in names else clean_mapping(event.attributes),
        exception=error,
    )
