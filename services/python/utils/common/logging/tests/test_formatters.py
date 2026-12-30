import json
import logging
import unittest

from ..config import load_config
from ..formatters import format_event
from ..models import ExceptionInfo, LogContext, LogEvent


class FormatterTests(unittest.TestCase):
    def test_json_preserves_schema(self) -> None:
        event = LogEvent("café\nsecond", attributes={"items": [1, False]})
        result = format_event(event, load_config())
        self.assertEqual(json.loads(result), event.to_dict())
        self.assertEqual(len(result.splitlines()), 1)

    def test_text_context_and_controls(self) -> None:
        event = LogEvent(
            "done\nnext\x1b",
            module="orders",
            line=9,
            context=LogContext(request_id="r1"),
        )
        result = format_event(event, load_config({"format": "text"}))
        self.assertIn(r"orders:9 - done\nnext\x1b", result)
        self.assertIn('request_id="r1"', result)
        self.assertNotIn("user_id", result)

    def test_redaction_and_exception(self) -> None:
        event = LogEvent(
            "password=secret",
            attributes={"x": [{"API-Key": "secret"}]},
            exception=ExceptionInfo(
                "Error", "password=secret", "Traceback\nError: password=secret\n"
            ),
        )
        for style in ("json", "text"):
            result = format_event(event, load_config({"format": style}))
            self.assertNotIn("secret", result)
            self.assertIn("Traceback", result)
            self.assertEqual(len(result.splitlines()), 1)
        self.assertEqual(event.message, "password=secret")

    def test_record_with_custom_redaction(self) -> None:
        config = load_config({"redaction": {"fields": ["customer"]}})
        record = logging.LogRecord("orders", 20, "orders.py", 1, "done", (), None)
        event = LogEvent.from_record(record, config, attributes={"customer": "private"})
        self.assertNotIn("private", format_event(event, config))
