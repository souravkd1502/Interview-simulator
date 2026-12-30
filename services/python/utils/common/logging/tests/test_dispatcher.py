import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import Mock

from ..config import LoggingConfig, load_config
from ..dispatcher import Dispatcher
from ..models import LogEvent
from ..sinks import BaseSink


class Capture(BaseSink):
    def __init__(self, config: LoggingConfig) -> None:
        super().__init__(config)
        self.write = Mock()
        self.ready = Event()

    def _write(self, events: list[LogEvent]) -> None:
        self.write(events)
        self.ready.set()


class DispatcherTests(unittest.TestCase):
    def test_flush_and_drain(self) -> None:
        config = load_config({"async": {"batch_size": 2}})
        sink = Capture(config)
        with Dispatcher(config, {"capture": sink}) as dispatcher:
            for i in range(3):
                dispatcher.emit(LogEvent(str(i)))
            dispatcher.flush()
            self.assertEqual(
                [len(c.args[0]) for c in sink.write.call_args_list], [2, 1]
            )
            dispatcher.emit(LogEvent("last"))
        self.assertEqual(sink.write.call_count, 3)
        dispatcher.close()
        with self.assertRaises(RuntimeError):
            dispatcher.emit(LogEvent("closed"))

    def test_interval(self) -> None:
        config = load_config({"async": {"flush_interval_seconds": 1}})
        sink = Capture(config)
        with Dispatcher(config, {"capture": sink}) as dispatcher:
            dispatcher.emit(LogEvent("timer"))
            self.assertTrue(sink.ready.wait(4))

    def test_overflow_and_isolation(self) -> None:
        config = load_config({"async": {"queue_size": 1, "batch_size": 1}})
        slow, fast = Capture(config), Capture(config)
        started, release = Event(), Event()

        def block(events: list[LogEvent]) -> None:
            started.set()
            release.wait(5)

        slow.write.side_effect = block
        with Dispatcher(config, {"slow": slow, "fast": fast}) as dispatcher:
            try:
                for i in range(3):
                    fast.ready.clear()
                    self.assertEqual(dispatcher.emit(LogEvent(str(i))), i < 2)
                    self.assertTrue(started.wait(2))
                    self.assertTrue(fast.ready.wait(2))
                self.assertEqual(dispatcher.stats["slow"]["dropped"], 1)
                with self.assertRaises(TimeoutError):
                    dispatcher.flush(timeout=0.01)
            finally:
                release.set()
        self.assertEqual(fast.write.call_count, 3)

    def test_error_recovery(self) -> None:
        config = load_config({"async": {"batch_size": 1}})
        sink = Capture(config)
        sink.write.side_effect = [OSError("failure"), None]
        with Dispatcher(config, {"sink": sink}) as dispatcher:
            dispatcher.emit(LogEvent("first"))
            dispatcher.emit(LogEvent("second"))
            dispatcher.flush()
            self.assertEqual(dispatcher.stats["sink"]["errors"], 1)
            self.assertTrue(sink.ready.is_set())

    def test_sync(self) -> None:
        config = load_config({"async": {"enabled": False}})
        sink = Capture(config)
        with Dispatcher(config, {"sink": sink}) as dispatcher:
            dispatcher.emit(LogEvent("password=secret"))
            self.assertNotIn("secret", sink.write.call_args.args[0][0].message)

    def test_sqlite_worker(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.db"
            config = load_config(
                {
                    "sinks": {
                        "console": {"enabled": False},
                        "sqlite": {"enabled": True, "path": str(path)},
                    }
                }
            )
            with Dispatcher(config) as dispatcher:
                dispatcher.emit(LogEvent("persist"))
            self.assertEqual(dispatcher.stats["sqlite"]["errors"], 0)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM log_events").fetchone(), (1,)
                )
