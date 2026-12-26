"""Topic 24 capacity checks against the pinned chart and model renders.

The tools pool runs the platform charts. The agents pool runs the model and the
agent workers. The core profile gives each pool one node. The totals are a lower
bound: they leave out the application services, the GKE system Pods and rollout
surges, and they do not prove readiness.
"""

from __future__ import annotations

import functools
import subprocess
from pathlib import Path

import pytest
import yaml

from edai2_charts import render_chart
from scripts.gke.topic24_capacity import managed_projections, pod_requests, workload_totals
from scripts.gke.topic24_postrender import render as postrender

ROOT = Path(__file__).resolve().parents[2]
LLMD_OVERLAY = ROOT / "infra/kustomize/llmd/overlays/cpu"

# What GKE leaves for Pods on one node: e2-highmem-4 for tools, n2-standard-8 for agents.
TOOLS_CPU, TOOLS_MEMORY_GIB = 3.92, 28.3
AGENTS_CPU, AGENTS_MEMORY_GIB = 7.91, 28.3
KEPT_STORES_GIB = {"postgres": 16, "valkey": 4, "redpanda": 8, "opensearch": 8, "airflow": 9, "prometheus": 8}


def _releases() -> list[str]:
    catalog = yaml.safe_load((ROOT / "infra/helm/edai2/releases.yaml").read_text(encoding="utf-8"))
    return [item["name"] for item in catalog["charts"] + catalog["oci_charts"] if not item["name"].endswith("-crds")]


@functools.lru_cache(maxsize=None)
def _release(name: str) -> list[dict]:
    return postrender([item for item in yaml.safe_load_all(render_chart(name)) if item])


@functools.lru_cache(maxsize=None)
def _model() -> list[dict]:
    rendered = subprocess.run(["kubectl", "kustomize", str(LLMD_OVERLAY)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert rendered.returncode == 0, rendered.stderr[:2000]
    return [item for item in yaml.safe_load_all(rendered.stdout) if item]


def _generated() -> dict[str, list[dict]]:
    """Pods that controllers create later: the gateway proxy and the agent workers at full scale."""
    files = [*(ROOT / "infra/agentgateway/edai2").glob("*.yaml"), *(ROOT / "infra/kagent/edai2").glob("*.yaml"),
             ROOT / "infra/security/topic24-capacity-defaults.yaml"]
    documents = [item for path in files for item in yaml.safe_load_all(path.read_text(encoding="utf-8")) if item]
    kinds = {item["metadata"]["name"]: item["kind"] for item in documents if item["kind"] in ("Gateway", "WorkerPool")}
    result: dict[str, list[dict]] = {"Gateway": [], "WorkerPool": []}
    for item in managed_projections(documents):
        result[kinds[item["metadata"]["name"].removeprefix("projection-")]].append(item)
    return result


def _totals(documents: list[dict], nodes: int = 2) -> tuple[float, float]:
    total = workload_totals(documents, eligible_nodes=nodes, peak=False)
    return total["cpu"], total["memory_gib"]


def _claims_gib(documents: list[dict]) -> float:
    total = 0.0
    for item in documents:
        spec = item.get("spec") or {}
        claims = [spec] * (item.get("kind") == "PersistentVolumeClaim")
        if item.get("kind") == "StatefulSet":
            claims = [claim["spec"] for claim in spec.get("volumeClaimTemplates") or []] * spec.get("replicas", 1)
        for claim in claims:
            size = claim["resources"]["requests"]["storage"]
            total += float(size[:-2]) / (1 if size.endswith("Gi") else 1024)
    return total


@pytest.mark.parametrize("release", _releases())
def test_every_platform_container_has_requests(release: str) -> None:
    for item in _release(release):
        if item.get("kind") in ("Deployment", "StatefulSet", "DaemonSet"):
            pod_requests(item["spec"]["template"]["spec"])  # Raises when a request is missing.


def test_platform_charts_fit_one_tools_node() -> None:
    per_release = {name: _totals(_release(name)) for name in _releases()}
    per_release["gateway"] = _totals(_generated()["Gateway"])
    cpu = sum(item[0] for item in per_release.values())
    memory = sum(item[1] for item in per_release.values())
    assert cpu <= TOOLS_CPU, f"{cpu:.2f} CPU does not fit: {per_release}"
    assert memory <= TOOLS_MEMORY_GIB, f"{memory:.2f} GiB does not fit: {per_release}"


def test_model_and_workers_fit_one_agents_node() -> None:
    generated = _generated()["WorkerPool"]
    assert len(generated) == 3
    model, workers = _totals(_model()), _totals(generated)
    assert model[0] + workers[0] <= AGENTS_CPU
    assert model[1] + workers[1] <= AGENTS_MEMORY_GIB


def test_only_one_model_runs_and_it_stays_on_the_agents_pool() -> None:
    deployments = {item["metadata"]["name"]: item["spec"] for item in _model() if item["kind"] == "Deployment"}
    assert deployments["llmd-primary"]["replicas"] == 1
    assert deployments["llmd-comparison"]["replicas"] == 0
    for spec in deployments.values():
        assert spec["template"]["spec"]["nodeSelector"] == {"edai2.pool": "agents"}


def test_disks_stay_inside_the_cost_envelope() -> None:
    """Every claim that a chart makes, one copy per replica, against the disk ceiling."""
    envelope = yaml.safe_load((ROOT / "configs/gke/cost_envelope.yaml").read_text(encoding="utf-8"))
    sizes = {name: _claims_gib(_release(name)) for name in _releases()}
    sizes["llmd"] = _claims_gib(_model())
    substrate = sizes.pop("substrate")
    assert {name: size for name, size in sizes.items() if size} == KEPT_STORES_GIB
    total = sum(sizes.values()) + substrate
    assert total <= envelope["ceilings"]["balanced_disk_gib"], f"{total} GiB: {sizes}, substrate {substrate}"


def test_opensearch_and_redpanda_stay_small() -> None:
    assert _totals(_release("opensearch"))[0] == pytest.approx(0.25)
    redpanda = next(container for item in _release("redpanda") if item.get("kind") == "StatefulSet"
                    for container in item["spec"]["template"]["spec"]["containers"] if container["name"] == "redpanda")
    assert redpanda["resources"]["requests"]["cpu"] in ("250m", 0.25)
