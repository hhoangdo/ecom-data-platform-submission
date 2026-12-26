"""Pinned chart controls required before the Topic 24 runtime lease."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_kagent_uses_external_database_and_pinned_worker():
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/kagent.yaml").read_text())
    assert values["database"]["postgres"]["urlFile"] == "/etc/edai2-database/url"
    assert values["database"]["postgres"]["bundled"]["enabled"] is False
    assert values["substrateWorkerPool"]["create"] is False
    for component in ("kmcp", "kagent-tools", "grafana-mcp", "querydoc", "k8s-agent",
                      "kgateway-agent", "istio-agent", "promql-agent", "observability-agent",
                      "argo-rollouts-agent", "helm-agent", "cilium-policy-agent", "cilium-manager-agent", "cilium-debug-agent", "oauth2-proxy"):
        assert values[component]["enabled"] is False, component
    substrate = values["controller"]["substrate"]
    assert substrate["ateApiEndpoint"] == "dns:///api.ate-system.svc:443"
    assert substrate["defaultWorkerPool"] == {"namespace": "edai2", "name": "edai2-coordinator"}


def test_model_configs_do_not_use_unsupported_context_field():
    docs = list(yaml.safe_load_all((ROOT / "infra/kagent/edai2/model-configs.yaml").read_text()))
    assert len(docs) == 3
    for doc in docs:
        assert doc["metadata"]["namespace"] == "edai2"
        assert "contextTokens" not in doc["spec"]


def test_workerpool_has_the_pinned_image_instead_of_synthetic_platform():
    docs = list(yaml.safe_load_all((ROOT / "infra/kagent/edai2/worker-pools.yaml").read_text()))
    pools = [doc for doc in docs if doc["kind"] == "WorkerPool"]
    assert {pool["metadata"]["name"] for pool in pools} == {"edai2-coordinator", "edai2-retrieval", "edai2-drift"}
    for pool in pools:
        assert pool["metadata"]["namespace"] == "edai2"
        assert pool["spec"] == {
            "replicas": 1,
            "ateomImage": "ghcr.io/kagent-dev/substrate/ateom-gvisor:v0.0.6",
            "selector": f"ate.dev/worker-pool={pool['metadata']['name']}",
        }


def test_all_remaining_oci_charts_have_verified_artifact_digests():
    catalog = yaml.safe_load((ROOT / "infra/helm/edai2/releases.yaml").read_text())
    charts = {entry["name"]: entry for entry in catalog.get("oci_charts", [])}
    assert set(charts) == {"agentgateway", "agentgateway-crds", "substrate", "substrate-crds", "kagent", "kagent-crds", "agentregistry"}
    for entry in charts.values():
        assert entry["repo"].startswith("oci://")
        assert entry["artifact_digest"].startswith("sha256:")
        assert len(entry["artifact_digest"]) == 71


def test_registry_excludes_bundled_database_and_uses_chart_secret_control():
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/agentregistry.yaml").read_text())
    assert values["database"]["postgres"]["bundled"]["enabled"] is False
    assert values["config"]["existingSecret"] == "agentregistry"


def test_registry_database_url_does_not_copy_postgres_admin_credentials():
    secret = yaml.safe_load((ROOT / "infra/security/external-secrets/agentregistry.yaml").read_text())
    assert all(entry["remoteRef"]["key"] == "edai2-platform-agentregistry" for entry in secret["spec"]["data"])
    assert 'index . "api-token"' in secret["spec"]["target"]["template"]["data"]["database-url"]
