from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

from scripts.llm.check_release_inputs import problems

EXAMPLE = json.loads(Path("configs/llm/l05-release-inputs.example.json").read_text(encoding="utf-8"))


def _changed(path: str, value: object) -> dict:
    inputs = copy.deepcopy(EXAMPLE)
    *parents, last = path.split(".")
    target = inputs
    for name in parents:
        target = target[name]
    if value is None:
        del target[last]
    else:
        target[last] = value
    return inputs


def test_example_is_complete_but_cannot_be_used_until_its_pending_values_are_measured() -> None:
    assert problems(EXAMPLE) == []
    assert any("release.revision is still pending" in item for item in problems(EXAMPLE, final=True))


@pytest.mark.parametrize(("path", "value", "message"), [
    ("serving", None, "serving is missing"),
    ("experiments.model.chat_base_url", None, "experiments.model.chat_base_url is missing"),
    ("chat_base_url", "http://203.0.113.7", "chat_base_url must use HTTPS or this computer"),
    ("retrieval_bearer_env", "abc123-value", "retrieval_bearer_env must name an environment variable"),
    ("serving.api_key", "abc", "serving.api_key looks like a credential value"),
    ("serving.restore", [["kubectl", "get", "pods"]], "serving.restore has a kubectl command without --kubeconfig and --context"),
    ("trace_readback_url", "http://127.0.0.1:8095/", "trace_readback_url needs {request_id}"),
])
def test_rejects_a_file_the_runners_cannot_use(path: str, value: object, message: str) -> None:
    assert message in problems(_changed(path, value))


def test_finds_a_secret_value_anywhere_in_the_file() -> None:
    assert "a secret value is in the file" in problems(_changed("release.revision", "x-hunter2hunter2-x"), secrets=["hunter2hunter2"])


def test_example_commands_change_the_flag_that_the_release_really_has() -> None:
    primary = next(yaml.safe_load_all(Path("infra/kustomize/llmd/overlays/cpu/primary.yaml").read_text(encoding="utf-8")))
    arguments = primary["spec"]["template"]["spec"]["containers"][0]["args"]
    for command in (*EXAMPLE["serving"]["arms"]["prefix-cache-off"], *EXAMPLE["serving"]["restore"]):
        if "patch" in command:
            for step in json.loads(command[command.index("--patch") + 1]):
                if "/args/" in step["path"]:
                    assert "prefix-caching" in arguments[int(step["path"].rsplit("/", 1)[1])]
