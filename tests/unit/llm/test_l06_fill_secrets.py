"""The generated values for Secret Manager."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


def _load():
    spec = importlib.util.spec_from_file_location("fill_secrets", ROOT / "scripts/gke/fill_secrets.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fill_secrets = _load()


def _properties_in_use() -> dict[str, set[str]]:
    used: dict[str, set[str]] = {"edai2-jenkins-controller": {"admin-user", "admin-password"}}
    for path in (ROOT / "infra/security/external-secrets").glob("*.yaml"):
        for item in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            for entry in item["spec"].get("data", []):
                used.setdefault(entry["remoteRef"]["key"], set()).add(entry["remoteRef"]["property"])
    return used


def test_every_property_the_release_reads_gets_a_value() -> None:
    values = fill_secrets.new_values()
    used = _properties_in_use()
    assert values.keys() == used.keys()
    assert {entry: names - values[entry].keys() for entry, names in used.items() if names - values[entry].keys()} == {}
    assert all(isinstance(value, str) and value for entry in values.values() for value in entry.values())


def test_values_are_new_each_time_and_long() -> None:
    first, second = fill_secrets.new_values(), fill_secrets.new_values()
    fixed = {("edai2-platform-postgres", "username"), ("edai2-platform-postgres", "database")}
    for entry, properties in first.items():
        for name, value in properties.items():
            if (entry, name) in fixed or name.endswith("user") or name.startswith("user"):
                continue
            assert value != second[entry][name], (entry, name)
            assert len(value) >= 32, (entry, name)


def test_the_chat_login_file_matches_its_password() -> None:
    login = fill_secrets.new_values()["edai2-ingress-chat-basic-auth"]
    user, _, stored = login["auth"].partition(":")
    raw = base64.b64decode(stored.removeprefix("{SSHA}"))
    assert user == login["username"]
    assert raw[:20] == hashlib.sha1(login["password"].encode() + raw[20:]).digest()


def test_the_airflow_key_and_the_registry_key_have_the_required_form() -> None:
    values = fill_secrets.new_values()
    assert len(base64.urlsafe_b64decode(values["edai2-platform-airflow"]["fernet-key"])) == 32
    bytes.fromhex(values["edai2-platform-agentregistry"]["session-secret"])


@pytest.fixture()
def calls(monkeypatch):
    seen: list[tuple[list[str], str | None]] = []

    def run(command, **options):
        seen.append((command, options.get("input")))

        class Done:
            returncode = 0
            stdout = "1\n" if "list" in command and "edai2-platform-grafana" in command else ""
        return Done()
    monkeypatch.setattr(fill_secrets.subprocess, "run", run)
    return seen


def test_values_go_only_to_standard_input_and_existing_entries_stay(calls, capsys) -> None:
    assert fill_secrets.main(["--project", "example-project"]) == 0
    added = {command[command.index("add") + 1]: text for command, text in calls if "add" in command}
    assert "edai2-platform-grafana" not in added
    assert len(added) == len(fill_secrets.new_values()) - 1
    output = capsys.readouterr().out + "".join(" ".join(command) for command, _ in calls)
    for text in added.values():
        for name, value in json.loads(text).items():
            assert len(value) < 32 or value not in output, name
    assert all("--project=example-project" in command for command, _ in calls)
