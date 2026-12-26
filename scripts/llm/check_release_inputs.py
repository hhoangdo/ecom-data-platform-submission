"""Check the file that tells the L05 test runners how to reach and change one release."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from urllib.parse import urlsplit

REQUIRED = (
    "evidence_kind", "release.revision", "release.images", "models.primary.name", "models.primary.revision",
    "models.comparison.name", "models.comparison.revision", "retrieval_base_url", "drift_base_url", "chat_base_url",
    "retrieval_bearer_env", "trace_readback_url", "ready_checks", "model_settings",
    "experiments.switch", "experiments.agent.chat_base_url", "experiments.agent.model_version_by_runtime",
    "experiments.model.chat_base_url", "experiments.model.model_version_by_runtime",
    "serving.base_url", "serving.model", "serving.arms.prefix-cache-off", "serving.arms.prefix-cache-on", "serving.restore", "serving.usage",
    "agent_startup.kubeconfig", "agent_startup.context", "agent_startup.namespace", "agent_startup.pools", "agent_startup.scaled_objects",
    "dashboards", "measured_resources", "cost",
)
CREDENTIAL = re.compile(r"password|secret|token$|api_?key|credential$", re.IGNORECASE)


def _values(value: object, path: str = "") -> Iterator[tuple[str, object]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _values(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list) and any(isinstance(item, (dict, list)) for item in value):
        for item in value:
            yield from _values(item, path)
    else:
        yield path, value


def _has(inputs: dict, path: str) -> bool:
    value: object = inputs
    for name in path.split("."):
        if not isinstance(value, dict) or name not in value:
            return False
        value = value[name]
    return True


def problems(inputs: dict, *, final: bool = False, secrets: Sequence[str] = ()) -> list[str]:
    """Return every reason that this file cannot be used. With final, a pending value is a reason too."""

    found = [f"{next(part for part in _prefixes(path) if not _has(inputs, part))} is missing"
             for path in REQUIRED if not _has(inputs, path)]
    for path, value in _values(inputs):
        name = path.rsplit(".", 1)[-1]
        if isinstance(value, list) and value and value[0] == "kubectl" and not {"--kubeconfig", "--context"} <= set(value):
            found.append(f"{path} has a kubectl command without --kubeconfig and --context")
        if not isinstance(value, str):
            continue
        if value.startswith("pending"):
            if final:
                found.append(f"{path} is still pending")
            continue
        if name.endswith("_env") and not re.fullmatch(r"[A-Z][A-Z0-9_]*", value):
            found.append(f"{path} must name an environment variable")
        elif not name.endswith("_env") and CREDENTIAL.search(name):
            found.append(f"{path} looks like a credential value")
        if name.endswith("_url"):
            url = urlsplit(value)
            if url.scheme != "https" and url.hostname not in {"127.0.0.1", "localhost"}:
                found.append(f"{path} must use HTTPS or this computer")
    if "{request_id}" not in inputs.get("trace_readback_url", ""):
        found.append("trace_readback_url needs {request_id}")
    if any(secret in json.dumps(inputs) for secret in secrets):
        found.append("a secret value is in the file")
    return list(dict.fromkeys(found))


def _prefixes(path: str) -> list[str]:
    parts = path.split(".")
    return [".".join(parts[:count]) for count in range(1, len(parts) + 1)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--final", action="store_true", help="reject values that are still pending")
    parser.add_argument("--secrets", type=Path, help="NAME=value file whose values must not appear in the inputs")
    args = parser.parse_args()
    lines = args.secrets.read_text(encoding="utf-8").splitlines() if args.secrets else []
    values = [value.strip().strip("'\"") for _, equals, value in (line.partition("=") for line in lines) if equals]
    found = problems(json.loads(args.inputs.read_text(encoding="utf-8")), final=args.final,
                     secrets=[value for value in values if len(value) >= 8])
    print("\n".join(found) or "The release inputs are complete.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
