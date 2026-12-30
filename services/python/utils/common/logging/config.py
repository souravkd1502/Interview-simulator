"""
Configuration for centralized_logger. Call load_config() once at startup.

Accepts a mapping or JSON/YAML path, optionally wrapped in a logging section.
Only YAML needs PyYAML. Azure credentials are resolved by sinks at runtime.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

import yaml

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


@dataclass(frozen=True)
class AsyncConfig:
    enabled: bool = True
    queue_size: int = 10000
    batch_size: int = 500
    flush_interval_seconds: int = 5


@dataclass(frozen=True)
class ContextConfig:
    auto_capture: bool = True
    include_hostname: bool = True
    include_process_id: bool = True
    include_trace_id: bool = True


@dataclass(frozen=True)
class PartitionConfig:
    enabled: bool = False
    strategy: str = "composite"
    fields: tuple[str, ...] = (
        "environment",
        "service",
        "year",
        "month",
        "day",
        "hour",
        "organization",
    )


@dataclass(frozen=True)
class SinkConfig:
    enabled: bool = False
    level: str | None = None  # Inherit the application level.


@dataclass(frozen=True)
class FileConfig(SinkConfig):
    path: str = "logs/application.jsonl"
    max_size_mb: int = 100
    backup_count: int = 10


@dataclass(frozen=True)
class SQLiteConfig(SinkConfig):
    path: str = "logs/application.db"


@dataclass(frozen=True)
class BlobConfig(SinkConfig):
    account_url_env: str = "AZURE_STORAGE_ACCOUNT_URL"
    container: str = "application-logs"
    compression: str = "gzip"


@dataclass(frozen=True)
class EventHubConfig(SinkConfig):
    namespace_env: str = "AZURE_EVENTHUB_NAMESPACE"
    hub_name: str = "application-logs"
    partition_key: str = "organization"


@dataclass(frozen=True)
class Sinks:
    console: SinkConfig = SinkConfig(enabled=True)
    file: FileConfig = FileConfig()
    sqlite: SQLiteConfig = SQLiteConfig()
    azure_monitor: SinkConfig = SinkConfig()  # APPLICATIONINSIGHTS_CONNECTION_STRING
    azure_blob: BlobConfig = BlobConfig()
    azure_eventhub: EventHubConfig = EventHubConfig()


@dataclass(frozen=True)
class RetentionConfig:
    local_days: int = 7
    archive_days: int = 365


@dataclass(frozen=True)
class RedactionConfig:
    fields: tuple[str, ...] = ("password", "authorization", "access_token", "api_key")


@dataclass(frozen=True)
class LoggingConfig:
    service: str = "DefaultService"
    environment: str = "development"
    level: str = "INFO"
    format: str = "json"
    async_config: AsyncConfig = AsyncConfig()
    context: ContextConfig = ContextConfig()
    partitioning: PartitionConfig = PartitionConfig()
    sinks: Sinks = Sinks()
    retention: RetentionConfig = RetentionConfig()
    redaction: RedactionConfig = RedactionConfig()


_CHOICES = {
    "format": ("json", "text"),
    "strategy": ("time", "tenant", "composite"),
    "compression": ("gzip", "none"),
    "level": ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
}


_Config = TypeVar("_Config", bound="DataclassInstance")


def _parse(model: type[_Config], data: object, path: str) -> _Config:
    """Build the nested frozen schema, reporting errors at the input key."""
    if not isinstance(data, Mapping):
        raise TypeError(f"{path} must be a mapping")
    schema = {
        ("async" if f.name == "async_config" else f.name): f for f in fields(model)
    }
    values = {}
    for key, value in data.items():
        location = f"{path}.{key}"
        if key not in schema:
            raise ValueError(f"Unknown setting: {location}")
        field = schema[key]
        kind = field.type
        if isinstance(kind, type) and is_dataclass(kind):
            value = _parse(kind, value, location)
        elif kind == tuple[str, ...]:
            if not isinstance(value, (list, tuple)) or not all(
                isinstance(item, str) and item.strip() for item in value
            ):
                raise ValueError(f"{location} must contain field names")
            value = tuple(item.strip() for item in value)
            if len(set(value)) != len(value):
                raise ValueError(f"{location} contains duplicate fields")
        elif kind is int:
            if type(value) is not int or value < 1:
                raise ValueError(f"{location} must be a positive integer")
        elif kind is bool:
            if type(value) is not bool:
                raise ValueError(f"{location} must be a boolean")
        elif kind == str | None and value is None:
            pass
        else:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{location} must be a nonempty string")
            value = value.strip()
            if key in _CHOICES:
                value = value.upper() if key == "level" else value.lower()
                if value not in _CHOICES[key]:
                    raise ValueError(f"{location} must be one of {_CHOICES[key]}")
        values[field.name] = value
    return model(**values)


def load_config(source: str | Path | Mapping[str, Any] | None = None) -> LoggingConfig:
    """Load and validate settings without creating files, clients or workers."""
    if source is None:
        return LoggingConfig()
    if isinstance(source, (str, Path)):
        path = Path(source)
        suffix = path.suffix.lower()
        content = path.read_text(encoding="utf-8-sig")
        if suffix == ".json":
            source = json.loads(content)
        elif suffix in (".yaml", ".yml"):
            source = yaml.safe_load(content)
        else:
            raise ValueError("Expected a .json, .yaml or .yml file")
    if isinstance(source, Mapping) and "logging" in source:
        source = source["logging"]
    config = _parse(LoggingConfig, source, "logging")
    worker = config.async_config
    if worker.enabled and worker.batch_size > worker.queue_size:
        raise ValueError("logging.async.batch_size exceeds queue_size")
    if not any(sink.enabled for sink in vars(config.sinks).values()):
        raise ValueError("logging.sinks requires at least one enabled destination")
    partition = config.partitioning
    if partition.enabled and partition.strategy == "composite" and not partition.fields:
        raise ValueError(
            "logging.partitioning.fields cannot be empty for composite routing"
        )
    return config
