"""Local destinations. Use one writer per file and one worker per sink."""

import json
import sqlite3
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import TextIO

from ..config import LoggingConfig
from ..formatters import format_event
from ..models import LogEvent
from ..partitioning import resolve_partition
from .basesink import BaseSink


class ConsoleSink(BaseSink):
    """Write to stdout or a caller-owned text stream."""

    def __init__(self, config: LoggingConfig, *, stream: TextIO | None = None) -> None:
        super().__init__(config, config.sinks.console)
        self.stream = sys.stdout if stream is None else stream

    def _write(self, events: list[LogEvent]) -> None:
        for event in events:
            self.stream.write(format_event(event, self.config) + "\n")
        self.flush()

    def flush(self) -> None:
        if self.settings.enabled:
            self.stream.flush()


class FileSink(BaseSink):
    """Insert partition directories before the configured filename.

    Rotate by UTF-8 byte count. A single oversized event stays intact.
    Handles close after each partition batch to bound open file usage.
    """

    def __init__(self, config: LoggingConfig) -> None:
        super().__init__(config, config.sinks.file)
        self.path = Path(config.sinks.file.path)
        self.limit = config.sinks.file.max_size_mb * 1024 * 1024

    def _rotate(self, path: Path) -> None:
        for index in range(self.config.sinks.file.backup_count, 0, -1):
            previous = (
                path if index == 1 else path.with_name(f"{path.name}.{index - 1}")
            )
            if previous.exists():
                previous.replace(path.with_name(f"{path.name}.{index}"))

    def _write(self, events: list[LogEvent]) -> None:
        groups: dict[str, list[LogEvent]] = defaultdict(list)
        for event in events:
            prefix = resolve_partition(event, self.config.partitioning)
            groups[prefix].append(event)
        for prefix, group in groups.items():
            path = self.path.parent / prefix / self.path.name
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = path.open("ab")
            try:
                for event in group:
                    line = (format_event(event, self.config) + "\n").encode("utf-8")
                    size = stream.tell()
                    if size and size + len(line) > self.limit:
                        stream.close()
                        self._rotate(path)
                        stream = path.open("ab")
                    stream.write(line)
            finally:
                stream.close()


class SQLiteSink(BaseSink):
    """Store full JSON events in log_events, separate from legacy logs.

    Open lazily on the writing thread. Close on that same thread.
    Replayed event IDs are ignored within this database.
    """

    def __init__(self, config: LoggingConfig) -> None:
        super().__init__(config, config.sinks.sqlite)
        self._db: sqlite3.Connection | None = None

    def _connection(self) -> sqlite3.Connection:
        if self._db is None:
            path = self.config.sinks.sqlite.path
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(path)
            try:
                db.execute("""
                    CREATE TABLE IF NOT EXISTS log_events (
                        event_id TEXT PRIMARY KEY NOT NULL,
                        timestamp TEXT NOT NULL,
                        level TEXT NOT NULL,
                        service TEXT NOT NULL,
                        partition_path TEXT NOT NULL,
                        payload TEXT NOT NULL
                    )
                """)
                db.execute("""CREATE INDEX IF NOT EXISTS idx_log_events_partition_time
                                ON log_events(partition_path, timestamp)""")
            except Exception:
                db.close()
                raise
            self._stack.callback(db.close)
            self._db = db
        return self._db

    def _rows(self, events: list[LogEvent]) -> Iterator[tuple[str, ...]]:
        for event in events:
            data = event.to_dict()
            yield (
                event.event_id,
                event.timestamp.isoformat(timespec="microseconds"),
                event.level,
                event.service,
                resolve_partition(event, self.config.partitioning),
                json.dumps(data, separators=(",", ":"), allow_nan=False),
            )

    def _write(self, events: list[LogEvent]) -> None:
        with self._connection() as db:
            db.executemany(
                """
                INSERT INTO log_events
                    (event_id, timestamp, level, service, partition_path, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO NOTHING
            """,
                self._rows(events),
            )
