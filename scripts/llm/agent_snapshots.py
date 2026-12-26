"""Give each agent a new Substrate snapshot after its settings change.

Substrate 0.0.6 starts an agent from a saved snapshot and does not renew it. When a template is deleted,
kagent creates it again with a new snapshot. Model settings and instructions are in the agent's Secret,
so a change there does not show in the template.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from collections.abc import Callable, Sequence

NAMESPACE = "edai2"


def _is_old(template: dict, kubectl: Callable[[list[str]], str]) -> bool:
    metadata = template["metadata"]
    # This reads only the times of the changes. The Secret's values stay in the cluster.
    changes = kubectl(["get", "secret", metadata["name"], "--output", "jsonpath={.metadata.managedFields[*].time}"]).split()
    return metadata["generation"] > 1 or max(changes, default="") > metadata["creationTimestamp"]


def renew(kubectl: Callable[[list[str]], str], names: Sequence[str], *, sleep: Callable[[float], None] = time.sleep) -> list[str]:
    """Renew old snapshots, wait until all are ready, and return the renewed names."""

    renewed: list[str] = []
    for _ in range(60):
        sleep(10)  # kagent needs a moment to write new settings.
        items = json.loads(kubectl(["get", "actortemplates.ate.dev", "--output", "json"]))["items"]
        templates = {item["metadata"]["name"]: item for item in items if item["metadata"]["name"] in names}
        old = [name for name, item in templates.items() if _is_old(item, kubectl)]
        for name in old:
            kubectl(["delete", "actortemplates.ate.dev", name, "--timeout", "60s"])
            renewed.append(name)
        if not old and all((templates.get(name, {}).get("status") or {}).get("phase") == "Ready" for name in names):
            return renewed
    raise TimeoutError("an agent snapshot did not get ready in 10 minutes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kubeconfig", required=True)
    parser.add_argument("--context", required=True)
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()

    def kubectl(command: list[str]) -> str:
        base = ["kubectl", "--kubeconfig", args.kubeconfig, "--context", args.context, "--namespace", NAMESPACE]
        return subprocess.run([*base, *command], check=True, capture_output=True, text=True, encoding="utf-8").stdout

    renewed = renew(kubectl, args.names)
    print("New snapshots:", ", ".join(renewed) or "none needed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
