"""Run from the logging directory with python -m unittest centralized_logger.tests.test_partitioning."""

import unittest
from datetime import datetime

from ..config import PartitionConfig
from ..models import LogContext, LogEvent
from ..partitioning import resolve_partition


class PartitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.event = LogEvent(
            "sample",
            timestamp=datetime.fromisoformat("2026-01-01T01:30:00+05:30"),
            context=LogContext(organization="OrgA", partition_key="stream"),
            attributes={"region": "a/b", "nested": [1]},
        )

    def test_disabled(self) -> None:
        self.assertEqual(resolve_partition(self.event, PartitionConfig()), "")

    def test_time_utc(self) -> None:
        self.assertEqual(
            resolve_partition(self.event, PartitionConfig(True, "time")),
            "year=2025/month=12/day=31/hour=20",
        )

    def test_tenant(self) -> None:
        config = PartitionConfig(True, "tenant")
        self.assertEqual(resolve_partition(self.event, config), "organization=OrgA")
        fallback = LogEvent("x", context=LogContext(partition_key="other"))
        self.assertEqual(resolve_partition(fallback, config), "organization=other")
        self.assertEqual(resolve_partition(LogEvent("x"), config), "organization=~")

    def test_composite(self) -> None:
        config = PartitionConfig(
            True, "composite", ("attributes.region", "day", "partition_key")
        )
        self.assertEqual(
            resolve_partition(self.event, config),
            "attributes.region=a%2Fb/day=31/partition_key=stream",
        )

    def test_path_characters(self) -> None:
        config = PartitionConfig(True, "tenant")
        event = LogEvent("x", context=LogContext(organization="../a\\b%~"))
        self.assertEqual(
            resolve_partition(event, config), "organization=%2E%2E%2Fa%5Cb%25%7E"
        )

    def test_nested_partition_value(self) -> None:
        config = PartitionConfig(True, "composite", ("attributes.nested",))
        with self.assertRaises(TypeError):
            resolve_partition(self.event, config)

    def test_invalid_fields(self) -> None:
        for key in ("../service", "unknown"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                resolve_partition(
                    self.event, PartitionConfig(True, "composite", (key,))
                )
