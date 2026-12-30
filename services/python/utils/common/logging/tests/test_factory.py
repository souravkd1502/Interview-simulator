import io
import json
import logging
import unittest
from contextlib import redirect_stdout
from typing import Any

from .. import configure, flush, get_logger, log_context, shutdown
from ..config import load_config


class FactoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.output = io.StringIO()
        redirect = redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        self.addCleanup(shutdown)

    def records(self) -> list[dict[str, Any]]:
        flush()
        return [json.loads(line) for line in self.output.getvalue().splitlines()]

    def test_module_logger(self) -> None:
        handlers = list(logging.getLogger().handlers)
        log = get_logger("orders")
        self.assertIs(log, get_logger("orders"))
        dispatcher = configure(service="shop")
        self.assertIs(dispatcher, configure(load_config({"service": "shop"})))
        with log_context(organization="A"):
            log.info("order %s", 42, order_id=42, extra={"password": "private"})
        (event,) = self.records()
        self.assertEqual(event["service"], "shop")
        self.assertEqual(event["module"], "orders")
        self.assertEqual(event["function"], "test_module_logger")
        self.assertEqual(event["organization"], "A")
        self.assertEqual(event["message"], "order 42")
        self.assertEqual(event["attributes"]["order_id"], 42)
        self.assertNotIn("private", self.output.getvalue())
        self.assertEqual(logging.getLogger().handlers, handlers)

    def test_exception(self) -> None:
        configure({"async": {"enabled": False}})
        try:
            raise ValueError("password=private")
        except ValueError:
            get_logger("orders").exception("failed")
        (event,) = self.records()
        self.assertEqual(event["exception"]["type"], "ValueError")
        self.assertNotIn("private", self.output.getvalue())

    def test_reconfigure_and_close(self) -> None:
        log = get_logger("worker")
        log.info("default")
        configure(service="second", level="WARNING")
        log.info("ignored")
        log.warning("new")
        shutdown()
        shutdown()
        self.assertEqual([e["message"] for e in self.records()], ["default", "new"])

    def test_validation(self) -> None:
        with self.assertRaises(ValueError):
            get_logger(" ")
        with self.assertRaises(TypeError):
            configure({}, level="DEBUG")
