"""Check the local agent runtime with one real question, and save what was observed."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from vina_bim_shop.llm.adapters.kagent import KagentHttpTransport
from vina_bim_shop.llm.contracts import ChatRequest

POOLS = {"edai2-coordinator", "edai2-retrieval", "edai2-drift"}
AGENTS = {"coordinator-v1-primary", "support", "drift"}
QUESTION = "What counts as customer order frequency?"


def kubectl(args: argparse.Namespace, *command: str) -> str:
    return subprocess.run(
        ["kubectl", "--kubeconfig", args.kubeconfig, "--context", args.context, "-n", "edai2", *command],
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout


def ready_pools(items: list[dict]) -> set[str]:
    return {item["metadata"]["name"] for item in items if (item.get("status") or {}).get("replicas", 0) >= 1}


def accepted_agents(items: list[dict]) -> set[str]:
    return {
        item["metadata"]["name"] for item in items
        if any(condition["type"] == "Accepted" and condition["status"] == "True"
               for condition in (item.get("status") or {}).get("conditions") or [])
    }


async def ask(url: str, key: str, timeout: float) -> dict:
    """Send one knowledge question through the gateway and read its recorded tool reply."""

    transport = KagentHttpTransport(url, key, timeout_seconds=timeout)
    request = ChatRequest(message=QUESTION, session_id=uuid4())
    started = time.perf_counter()
    reply = await transport("coordinator-v1-primary", request, "support")
    evidence = reply.knowledge_evidence
    return {
        "question": QUESTION, "seconds": round(time.perf_counter() - started, 3), "task_id": reply.agent_task_id,
        "tool_calls": [call.model_dump(mode="json") for call in reply.tool_calls],
        "knowledge_evidence": evidence.model_dump(mode="json") if evidence else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kubeconfig", required=True)
    parser.add_argument("--context", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--url", default="http://127.0.0.1:18080/a2a/coordinator/edai2")
    parser.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args()

    pools = json.loads(kubectl(args, "get", "workerpools.ate.dev", "-o", "json"))["items"]
    agents = json.loads(kubectl(args, "get", "sandboxagents.kagent.dev", "-o", "json"))["items"]
    templates = json.loads(kubectl(args, "get", "actortemplates.ate.dev", "-o", "json"))["items"]
    objects = kubectl(args, "exec", "--namespace", "ate-system", "deployment/rustfs", "--", "ls", "-R", "/data/ate-snapshots").splitlines()
    try:
        answer = asyncio.run(ask(args.url, os.environ["EDAI2_COORDINATOR_A2A_KEY"], args.timeout))
    except Exception as error:  # Save the cluster state even when the question fails.
        answer = {"question": QUESTION, "error": f"{type(error).__name__}: {error}"}

    checks = {
        "three_pools_ready": POOLS <= ready_pools(pools),
        "three_agent_types_accepted": AGENTS <= accepted_agents(agents),
        "snapshot_saved": any("agent-substrate" in line for line in objects),
        "task_completed": "task_id" in answer,
        "original_tool_reply_read": bool(answer.get("knowledge_evidence")),
    }
    report = {
        "checks": checks, "answer": answer, "pools_ready": sorted(ready_pools(pools)),
        "agents": {item["metadata"]["name"]: (item.get("status") or {}).get("conditions") for item in agents},
        "actor_templates": {item["metadata"]["name"]: item.get("status") for item in templates},
        "snapshot_listing": objects,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, passed in checks.items():
        print(f"{'pass' if passed else 'FAIL'} {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
