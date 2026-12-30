"""Bounded per-destination delivery. Use Dispatcher as a context manager.

emit returns False if any queue rejected the event. Failed batches are counted,
not retried: a destination may already have written part of a batch. Inspect
stats for per-sink totals. Flush and close wait for delivery attempts, not
remote persistence. A timed-out close continues draining in the background.
"""

import logging
from collections import deque
from collections.abc import Callable, Mapping
from threading import Condition, Event, RLock, Thread
from time import monotonic
from typing import Self

from .config import AsyncConfig, LoggingConfig
from .models import LogEvent
from .redaction import redact_event
from .sinks import (
    AzureBlobSink,
    AzureEventHubSink,
    AzureMonitorSink,
    BaseSink,
    ConsoleSink,
    FileSink,
    SQLiteSink,
)

_BUILTINS: dict[str, Callable[[LoggingConfig], BaseSink]] = {
    "console": ConsoleSink,
    "file": FileSink,
    "sqlite": SQLiteSink,
    "azure_monitor": AzureMonitorSink,
    "azure_eventhub": AzureEventHubSink,
    "azure_blob": AzureBlobSink,
}


class _Worker:
    """Only this thread calls the sink, including SQLite initialization and close."""

    def __init__(self, name: str, sink: BaseSink, options: AsyncConfig) -> None:
        self.sink = sink
        self.options = options
        self.pending: deque[LogEvent | Event] = deque()
        self.condition = Condition()
        self.stopping = False
        self.queued = self.dropped = self.errors = 0
        self.last_error: str | None = None
        self.thread = Thread(target=self._run, name=f"log-{name}", daemon=True)
        self.thread.start()

    def submit(self, item: LogEvent) -> bool:
        with self.condition:
            if self.queued >= self.options.queue_size:
                self.dropped += 1
                return False
            self.queued += 1
            self.pending.append(item)
            self.condition.notify()
            return True

    def barrier(self) -> Event:
        done = Event()
        with self.condition:
            if self.pending and isinstance(self.pending[-1], Event):
                return self.pending[-1]
            self.pending.append(done)
            self.condition.notify()
        return done

    def stop(self) -> None:
        with self.condition:
            self.stopping = True
            self.condition.notify()

    def snapshot(self) -> dict[str, int | str | None]:
        with self.condition:
            return {
                "queued": self.queued,
                "dropped": self.dropped,
                "errors": self.errors,
                "last_error": self.last_error,
            }

    def _attempt(self, operation: Callable[..., None], *args: object) -> None:
        try:
            operation(*args)
        except Exception as exc:  # noqa: BLE001
            # Avoid recursive logging and exposing credentials in exception text.
            with self.condition:
                self.errors += 1
                self.last_error = type(exc).__name__

    def _run(self) -> None:
        try:
            while True:
                with self.condition:
                    self.condition.wait_for(lambda: bool(self.pending) or self.stopping)
                    if not self.pending:
                        return
                    batch: list[LogEvent] = []
                    deadline = monotonic() + self.options.flush_interval_seconds
                    while len(batch) < self.options.batch_size:
                        if self.pending:
                            item = self.pending[0]
                            if isinstance(item, Event):
                                break
                            batch.append(item)
                            self.pending.popleft()
                            self.queued -= 1
                        elif self.stopping or monotonic() >= deadline:
                            break
                        else:
                            self.condition.wait(max(0, deadline - monotonic()))
                    marker = None if batch else self.pending.popleft()
                if batch:
                    self._attempt(self.sink.emit_batch, batch)
                else:
                    self._attempt(self.sink.flush)
                    assert isinstance(marker, Event)
                    marker.set()
        finally:
            self._attempt(self.sink.close)


class Dispatcher:
    """Own enabled sinks or a caller-supplied mapping of names to sink instances.

    Synchronous mode waits for each event on the caller thread. Use that mode
    on a single thread when SQLite is enabled. Async mode owns one worker per sink.
    """

    def __init__(
        self, config: LoggingConfig, sinks: Mapping[str, BaseSink] | None = None
    ) -> None:
        self.config = config
        self._lock = RLock()
        self._closed = False
        self._sinks = (
            dict(sinks)
            if sinks is not None
            else {
                name: cls(config)
                for name, cls in _BUILTINS.items()
                if getattr(config.sinks, name).enabled
            }
        )
        if not self._sinks or len({id(s) for s in self._sinks.values()}) != len(
            self._sinks
        ):
            raise ValueError("Supply at least one sink and distinct instances")
        self._workers: dict[str, _Worker] = {}
        if config.async_config.enabled:
            for name, sink in self._sinks.items():
                self._workers[name] = _Worker(name, sink, config.async_config)

    @property
    def stats(self) -> dict[str, dict[str, int | str | None]]:
        return {name: worker.snapshot() for name, worker in self._workers.items()}

    def emit(self, event: LogEvent) -> bool:
        with self._lock:
            if self._closed:
                raise RuntimeError("Dispatcher is closed")
            safe = redact_event(event, self.config.redaction)
            accepted = True
            failure = None
            for name, sink in self._sinks.items():
                if not sink.settings.enabled:
                    continue
                if logging.getLevelName(safe.level) < logging.getLevelName(
                    sink.settings.level or self.config.level
                ):
                    continue
                if self._workers:
                    if not self._workers[name].submit(safe):
                        accepted = False
                else:
                    try:
                        sink.emit(safe)
                    except Exception as exc:  # noqa: BLE001
                        failure = failure or exc
            if failure:
                raise failure
            return accepted

    def _sync_all(self, method: str) -> None:
        failure = None
        for sink in self._sinks.values():
            try:
                getattr(sink, method)()
            except Exception as exc:  # noqa: BLE001
                failure = failure or exc
        if failure:
            raise failure

    def flush(self, timeout: float = 30) -> None:
        with self._lock:
            if self._closed:
                raise RuntimeError("Dispatcher is closed")
            if not self._workers:
                return self._sync_all("flush")
            markers = [worker.barrier() for worker in self._workers.values()]
        deadline = monotonic() + timeout
        for marker in markers:
            if not marker.wait(max(0, deadline - monotonic())):
                raise TimeoutError("Log flush timed out")

    def close(self, timeout: float = 30) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                if not self._workers:
                    return self._sync_all("close")
                for worker in self._workers.values():
                    worker.stop()
        deadline = monotonic() + timeout
        for worker in self._workers.values():
            worker.thread.join(max(0, deadline - monotonic()))
            if worker.thread.is_alive():
                raise TimeoutError("Log shutdown timed out")

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
