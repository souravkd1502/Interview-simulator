import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ..config import load_config
from ..models import LogContext, LogEvent
from ..sinks import ConsoleSink, FileSink, SQLiteSink


class LocalSinkTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "logs"
        self.db = self.root / "test.db"
        self.config = load_config(
            {
                "partitioning": {"enabled": True, "strategy": "tenant"},
                "sinks": {
                    "console": {"enabled": True, "level": "WARNING"},
                    "file": {
                        "enabled": True,
                        "path": str(self.root / "app.jsonl"),
                        "max_size_mb": 1,
                        "backup_count": 1,
                    },
                    "sqlite": {"enabled": True, "path": str(self.db)},
                },
            }
        )
        self.events = [
            LogEvent(
                "hello",
                level=level,
                context=LogContext(organization=org),
                attributes={"password": "secret"},
            )
            for org, level in (("A", "INFO"), ("B", "WARNING"))
        ]

    def test_console(self) -> None:
        output = io.StringIO()
        with ConsoleSink(self.config, stream=output) as sink:
            sink.emit_batch(self.events)
        self.assertNotIn("secret", output.getvalue())
        self.assertEqual(json.loads(output.getvalue())["organization"], "B")

    def test_rotation(self) -> None:
        path = self.root / "organization=A" / "app.jsonl"
        with FileSink(self.config) as sink:
            sink.emit_batch(self.events)
            self.assertNotIn("secret", path.read_text())
            self.assertTrue((self.root / "organization=B" / "app.jsonl").exists())
            for char in "xyz":
                sink.emit(LogEvent(char * 600000, context=self.events[0].context))
        self.assertEqual(json.loads(path.read_text())["message"][0], "z")
        self.assertEqual(
            json.loads(path.with_suffix(".jsonl.1").read_text())["message"][0], "y"
        )
        self.assertFalse(path.with_suffix(".jsonl.2").exists())

    def test_sqlite_replay(self) -> None:
        with SQLiteSink(self.config) as sink:
            sink.emit_batch(self.events)
            sink.emit(self.events[0])
        with closing(sqlite3.connect(self.db)) as db:
            rows = db.execute(
                "SELECT partition_path, payload FROM log_events ORDER BY 1"
            ).fetchall()
        self.assertEqual([row[0] for row in rows], ["organization=A", "organization=B"])
        self.assertNotIn("secret", str(rows))

    def test_sqlite_rollback(self) -> None:
        with SQLiteSink(self.config) as sink, self.assertRaises(ValueError):
            sink.emit_batch(
                [
                    self.events[0],
                    LogEvent("bad", context=LogContext(organization="x" * 300)),
                ]
            )
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM log_events").fetchone(), (0,)
            )

    def test_disabled(self) -> None:
        config = load_config(
            {
                "sinks": {
                    "file": {"path": str(self.root / "app.jsonl")},
                    "sqlite": {"path": str(self.db)},
                }
            }
        )
        for cls in (FileSink, SQLiteSink):
            with cls(config) as sink:
                sink.emit_batch(self.events)
        self.assertFalse(self.root.exists())
