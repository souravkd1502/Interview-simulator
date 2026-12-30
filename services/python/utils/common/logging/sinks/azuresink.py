"""Optional Azure destinations. Clients are initialized on first delivery.

Blob: azure-storage-blob + azure-identity. Event Hubs: azure-eventhub +
azure-identity. Monitor: azure-monitor-opentelemetry-exporter + opentelemetry-sdk.
Provision the container and hub separately. Use DefaultAzureCredential for
storage and streaming, and APPLICATIONINSIGHTS_CONNECTION_STRING for Monitor.
"""

import gzip
import json
import logging
import os
from collections import defaultdict
from collections.abc import Callable
from contextlib import ExitStack
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from ..config import LoggingConfig
from ..models import LogEvent
from ..partitioning import resolve_partition
from .basesink import BaseSink

if TYPE_CHECKING:
    from azure.eventhub import EventHubProducerClient
    from azure.storage.blob import ContainerClient
    from opentelemetry.sdk._logs import LoggerProvider


def _json(event: LogEvent) -> str:
    return json.dumps(event.to_dict(), separators=(",", ":"), allow_nan=False)


def _setting(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise ValueError(f"Missing environment variable: {key}")
    return value


class AzureBlobSink(BaseSink):
    """Write one JSON Lines blob per partition per batch."""

    def __init__(
        self, config: LoggingConfig, *, client: "ContainerClient | None" = None
    ) -> None:
        super().__init__(config, config.sinks.azure_blob)
        self._client = client

    def _container(self) -> "ContainerClient":
        if self._client is None:
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import ContainerClient

            url = _setting(self.config.sinks.azure_blob.account_url_env)
            with ExitStack() as stack:
                credential = stack.enter_context(DefaultAzureCredential())
                self._client = stack.enter_context(
                    ContainerClient(
                        url,
                        self.config.sinks.azure_blob.container,
                        credential=credential,
                    )
                )
                self._stack.push(stack.pop_all())
        return self._client

    def _write(self, events: list[LogEvent]) -> None:
        groups: dict[str, list[str]] = defaultdict(list)
        for event in events:
            prefix = resolve_partition(event, self.config.partitioning)
            groups[prefix].append(_json(event))
        for prefix, lines in groups.items():
            name = (prefix + "/" if prefix else "") + uuid4().hex + ".jsonl"
            payload = ("\n".join(lines) + "\n").encode()
            if self.config.sinks.azure_blob.compression == "gzip":
                name += ".gz"
                payload = gzip.compress(payload)
            self._container().upload_blob(name=name, data=payload, overwrite=False)


class AzureEventHubSink(BaseSink):
    """Group by an event field such as organization, independent of archive paths."""

    def __init__(
        self,
        config: LoggingConfig,
        *,
        client: "EventHubProducerClient | None" = None,
        event_factory: Callable[[str], Any] | None = None,
    ) -> None:
        super().__init__(config, config.sinks.azure_eventhub)
        self._client = client
        self._factory = event_factory

    def _producer(self) -> "EventHubProducerClient":
        if self._client is None:
            from azure.eventhub import EventHubProducerClient
            from azure.identity import DefaultAzureCredential

            namespace = _setting(self.config.sinks.azure_eventhub.namespace_env)
            with ExitStack() as stack:
                credential = stack.enter_context(DefaultAzureCredential())
                self._client = stack.enter_context(
                    EventHubProducerClient(
                        fully_qualified_namespace=namespace,
                        eventhub_name=self.config.sinks.azure_eventhub.hub_name,
                        credential=credential,
                    )
                )
                self._stack.push(stack.pop_all())
        return self._client

    def _write(self, events: list[LogEvent]) -> None:
        if self._factory is None:
            from azure.eventhub import EventData

            self._factory = EventData
        groups: dict[str, list[LogEvent]] = defaultdict(list)
        field = self.config.sinks.azure_eventhub.partition_key
        for event in events:
            data = event.to_dict()
            key = data.get(field, event.attributes.get(field))
            if not isinstance(key, str) or not key.strip():
                raise ValueError(
                    f"Missing or invalid Event Hubs partition key: {field}"
                )
            groups[key].append(event)
        producer = self._producer()
        for key, group in groups.items():
            batch = producer.create_batch(partition_key=key)
            for event in group:
                item = self._factory(_json(event))
                try:
                    batch.add(item)
                except ValueError:
                    if not len(batch):
                        raise
                    producer.send_batch(batch)
                    batch = producer.create_batch(partition_key=key)
                    batch.add(item)
            producer.send_batch(batch)


class AzureMonitorSink(BaseSink):
    """Use an isolated OpenTelemetry provider without modifying root logging."""

    def __init__(
        self, config: LoggingConfig, *, handler: logging.Handler | None = None
    ) -> None:
        super().__init__(config, config.sinks.azure_monitor)
        self._handler = handler
        self._provider: LoggerProvider | None = None

    def _initialize(self) -> None:
        from azure.monitor.opentelemetry.exporter import AzureMonitorLogExporter
        from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.resources import Resource

        exporter = AzureMonitorLogExporter(
            connection_string=_setting("APPLICATIONINSIGHTS_CONNECTION_STRING")
        )
        provider = LoggerProvider(
            resource=Resource.create({"service.name": self.config.service}),
            shutdown_on_exit=False,
        )
        self._stack.callback(provider.shutdown)
        provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
        self._provider = provider
        self._handler = LoggingHandler(logger_provider=provider)

    def _write(self, events: list[LogEvent]) -> None:
        if self._handler is None:
            self._initialize()
        assert self._handler is not None
        for event in events:
            record = logging.LogRecord(
                event.module or event.service,
                logging.getLevelName(event.level),
                "",
                event.line or 0,
                event.message,
                (),
                None,
                event.function,
            )
            record.created = event.timestamp.timestamp()
            for key, value in event.to_dict().items():
                if value is None or key == "message":
                    continue
                if key == "module":
                    key = "source_module"
                if isinstance(value, dict):
                    value = json.dumps(value, separators=(",", ":"))
                setattr(record, key, value)
            self._handler.handle(record)

    def flush(self) -> None:
        if (
            self._provider is not None
            and not self._closed
            and not self._provider.force_flush()
        ):
            raise TimeoutError("Azure Monitor flush timed out")
