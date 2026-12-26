"""An agent must start with its current settings, not with an older saved snapshot."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CREATED, LATER, EARLIER = "2026-12-26T01:46:44Z", "2026-12-26T02:52:09Z", "2026-12-25T15:00:32Z"


@pytest.fixture()
def snapshots():
    spec = importlib.util.spec_from_file_location("agent_snapshots", ROOT / "scripts/llm/agent_snapshots.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Cluster:
    """Keep templates and the time of each agent's last settings change."""

    def __init__(self, **agents: tuple[int, str]) -> None:
        self.templates = {name: {"generation": generation, "created": CREATED, "phase": "Ready"} for name, (generation, _) in agents.items()}
        self.settings = {name: f"{EARLIER} {time}" for name, (_, time) in agents.items()}
        self.deleted: list[str] = []
        self.never_ready = False

    def kubectl(self, command: list[str]) -> str:
        if command[:2] == ["get", "secret"]:
            assert command[3:] == ["--output", "jsonpath={.metadata.managedFields[*].time}"], "the values must stay in the cluster"
            return self.settings[command[2]]
        if command[0] == "delete":
            self.deleted.append(command[2])
            self.templates[command[2]] = {"generation": 1, "created": "2026-12-26T03:00:00Z", "phase": "Pending"}
            return ""
        items = [{"metadata": {"name": name, "generation": item["generation"], "creationTimestamp": item["created"]},
                  "status": {"phase": item["phase"]}} for name, item in self.templates.items()]
        if not self.never_ready:
            for item in self.templates.values():
                item["phase"] = "Ready"
        return json.dumps({"items": items})


def test_new_settings_in_the_secret_renew_the_snapshot(snapshots) -> None:
    """kagent keeps model settings in a Secret. The template itself does not change with them."""
    cluster = Cluster(support=(1, EARLIER), coordinator=(1, LATER))
    assert snapshots.renew(cluster.kubectl, ("support", "coordinator"), sleep=lambda _: None) == ["coordinator"]
    assert cluster.deleted == ["coordinator"]


def test_a_changed_template_renews_the_snapshot(snapshots) -> None:
    cluster = Cluster(support=(2, EARLIER))
    assert snapshots.renew(cluster.kubectl, ("support",), sleep=lambda _: None) == ["support"]


def test_other_agents_stay_untouched(snapshots) -> None:
    cluster = Cluster(support=(1, EARLIER), drift=(5, LATER))
    assert snapshots.renew(cluster.kubectl, ("support",), sleep=lambda _: None) == []
    assert cluster.deleted == []


def test_a_snapshot_that_never_gets_ready_is_an_error(snapshots) -> None:
    cluster = Cluster(support=(2, EARLIER))
    cluster.never_ready = True
    with pytest.raises(TimeoutError, match="snapshot"):
        snapshots.renew(cluster.kubectl, ("support",), sleep=lambda _: None)
