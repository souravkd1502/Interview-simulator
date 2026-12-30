import gzip
import json
import unittest
from unittest.mock import Mock

from ..config import load_config
from ..models import LogContext, LogEvent
from ..sinks import AzureBlobSink, AzureEventHubSink, AzureMonitorSink, BaseSink


class Batch(list[str]):
    def add(self, item: str) -> None:
        if self:
            raise ValueError("full")
        self.append(item)


class SinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(
            {
                "partitioning": {"enabled": True, "strategy": "tenant"},
                "sinks": {
                    "azure_monitor": {"enabled": True, "level": "WARNING"},
                    "azure_blob": {"enabled": True},
                    "azure_eventhub": {"enabled": True},
                },
            }
        )
        self.events = [
            LogEvent(
                "hello",
                level="WARNING",
                context=LogContext(organization=k),
                attributes={"password": "secret"},
            )
            for k in ("A", "A", "B")
        ]

    def test_blob(self) -> None:
        client = Mock()
        with AzureBlobSink(self.config, client=client) as sink:
            sink.emit_batch(self.events)
        a, b = client.upload_blob.call_args_list
        self.assertTrue(a.kwargs["name"].startswith("organization=A/"))
        self.assertTrue(b.kwargs["name"].startswith("organization=B/"))
        lines = gzip.decompress(a.kwargs["data"]).splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["attributes"]["password"], "[REDACTED]")

    def test_hub(self) -> None:
        client = Mock()
        client.create_batch.side_effect = lambda **kw: Batch()
        with AzureEventHubSink(self.config, client=client, event_factory=str) as sink:
            sink.emit_batch(self.events)
            with self.assertRaises(ValueError):
                sink.emit(LogEvent("missing organization"))
        self.assertEqual(
            [c.kwargs["partition_key"] for c in client.create_batch.call_args_list],
            ["A", "A", "B"],
        )
        self.assertEqual(client.send_batch.call_count, 3)

    def test_monitor(self) -> None:
        handler = Mock()
        with AzureMonitorSink(self.config, handler=handler) as sink:
            sink.emit(LogEvent("below threshold"))
            sink.emit(self.events[0])
        handler.handle.assert_called_once()
        record = handler.handle.call_args.args[0]
        self.assertEqual(record.organization, "A")
        self.assertNotIn("secret", record.attributes)

    def test_extension(self) -> None:
        output: list[LogEvent] = []

        class MemorySink(BaseSink):
            def _write(self, events: list[LogEvent]) -> None:
                output.extend(events)

        with MemorySink(self.config) as sink:
            sink.emit(self.events[0])
        self.assertEqual(output[0].attributes["password"], "[REDACTED]")
        with self.assertRaises(RuntimeError):
            sink.emit(self.events[0])

    def test_disabled(self) -> None:
        with AzureBlobSink(load_config()) as sink:
            sink.emit(self.events[0])
