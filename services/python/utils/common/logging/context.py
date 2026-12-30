"""
Request and job metadata for synchronous functions and asyncio tasks.

Use a regular with block even in async functions. New asyncio tasks inherit
the context at creation. For thread pools use asyncio.to_thread or submit
copy_context().run with a fresh contextvars.copy_context() per submission.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace

from .models import LogContext

__all__ = ["get_context", "log_context"]

_current: ContextVar[LogContext | None] = ContextVar(
    "centralized_logger.context", default=None
)


def get_context() -> LogContext:
    """Return the immutable metadata active in this execution context."""
    ctx = _current.get()
    if ctx is None:
        ctx = LogContext()
        _current.set(ctx)
    return ctx


@contextmanager
def log_context(**fields: str | None) -> Iterator[LogContext]:
    """Temporarily override LogContext fields and restore them on exit.

    Omitted fields are inherited. Pass None to clear an inherited value.

    Example:
        with log_context(organization="OrgA", request_id="REQ001"):
            with log_context(user_id="U100"):
                process_order()
    """
    scope = replace(get_context(), **fields)
    token = _current.set(scope)
    try:
        yield scope
    finally:
        _current.reset(token)
