"""Read topic names and settings from `infra/kafka/topics.yaml`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


TOPICS_CONFIG_PATH = Path(__file__).resolve().parents[3] / "infra" / "kafka" / "topics.yaml"


def load_topic_config(path: str | Path = TOPICS_CONFIG_PATH) -> dict[str, Any]:
    """Return the parsed topic file; raise when its top level is not a mapping."""
    with Path(path).open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected topic config mapping in {path}")
    return data


def source_topic_names(path: str | Path = TOPICS_CONFIG_PATH) -> list[str]:
    """Return the topics that the generator writes to, including the dead-letter topic."""
    return list(load_topic_config(path)["source_topics"])


def derived_placeholder_topic_names(path: str | Path = TOPICS_CONFIG_PATH) -> list[str]:
    """Return the topics for real-time metrics, alerts and corrections."""
    return list(load_topic_config(path)["derived_placeholder_topics"])


def feature_update_topic_names(path: str | Path = TOPICS_CONFIG_PATH) -> list[str]:
    """Return the customer feature update topic and its dead-letter topic."""
    return list(load_topic_config(path)["feature_update_topics"])


def feature_update_consumer_groups() -> tuple[str, str]:
    """Return the fixed consumer group IDs of the Feast offline and online writers, in that order."""
    return ("edai2-feast-offline-writer-v1", "edai2-feast-online-writer-v1")


def all_topic_names(path: str | Path = TOPICS_CONFIG_PATH) -> list[str]:
    """Return the source, derived and feature update topics, in that order."""
    return [*source_topic_names(path), *derived_placeholder_topic_names(path), *feature_update_topic_names(path)]
