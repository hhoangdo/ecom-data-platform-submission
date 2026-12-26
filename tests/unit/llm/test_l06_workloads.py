"""The services, writers, agents and secrets, as Kubernetes would receive them."""

from __future__ import annotations

import subprocess
from functools import cache
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
HELM = ROOT / "infra/helm/edai2"
SERVICES = {"retrieval-agent": ("retrieval-agent", "retrieval"), "drift-agent": ("drift-agent", "drift"),
            "coordinator": ("coordinator-agent", "coordinator")}
WRITERS = ("feast-offline-writer", "feast-online-writer")
STORE = "edai2-secret-manager"


@cache
def _render(name: str) -> dict[tuple[str, str], dict]:
    chart, files = "worker", [HELM / f"workloads/{name}.yaml"]
    if name in SERVICES:
        values, workload = SERVICES[name]
        chart, files = "service-agent", [HELM / f"values/{values}.yaml", HELM / f"workloads/{workload}.yaml"]
    command = ["helm", "template", name, str(HELM / chart), "--set", "image.repository=registry.test/service",
               "--set", "image.tag=abc", "--set", "substrate.bucketName=bucket"]
    for file in files:
        command += ["--values", str(file)]
    text = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return {(item["kind"], item["metadata"]["name"]): item for item in yaml.safe_load_all(text) if item}


def _pod(name: str) -> dict:
    return _render(name)["Deployment", name]["spec"]["template"]["spec"]


def _env(name: str) -> dict[str, dict]:
    return {item["name"]: item for item in _pod(name)["containers"][0]["env"]}


@cache
def _external_secrets() -> dict[tuple[str, str], dict]:
    found = {}
    for path in (ROOT / "infra/security/external-secrets").glob("*.yaml"):
        for item in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            if item and item["kind"] == "ExternalSecret":
                found[item["metadata"]["namespace"], item["spec"]["target"]["name"]] = item
    return found


def _secret_keys(namespace: str, name: str) -> set[str]:
    spec = _external_secrets()[namespace, name]["spec"]
    template = spec["target"].get("template", {}).get("data")
    return set(template) if template else {item["secretKey"] for item in spec["data"]}


@pytest.mark.parametrize("name", [*SERVICES, *WRITERS])
def test_every_secret_a_pod_reads_has_a_source(name: str) -> None:
    for item in _env(name).values():
        reference = item.get("valueFrom", {}).get("secretKeyRef")
        if reference:
            assert reference["key"] in _secret_keys("edai2", reference["name"]), item["name"]


@pytest.mark.parametrize("name", [*SERVICES, *WRITERS])
def test_every_pod_runs_on_the_tools_pool_and_is_scraped(name: str) -> None:
    pod = _pod(name)
    annotations = _render(name)["Deployment", name]["spec"]["template"]["metadata"]["annotations"]

    assert pod["nodeSelector"] == {"edai2.pool": "tools"}
    assert annotations["prometheus.io/port"] == "8080"
    assert pod["containers"][0]["ports"] == [{"name": "http", "containerPort": 8080}]


@pytest.mark.parametrize("name", list(SERVICES))
def test_each_api_scales_from_two_to_three_and_never_drops_below_one_ready_copy(name: str) -> None:
    objects = _render(name)

    assert objects["Deployment", name]["spec"]["strategy"]["rollingUpdate"] == {"maxUnavailable": 0, "maxSurge": 1}
    spec = objects["ScaledObject", name]["spec"]
    assert (spec["minReplicaCount"], spec["maxReplicaCount"]) == (2, 3)


@pytest.mark.parametrize("name, files", [
    ("retrieval-agent", ["embedding", "section03"]), ("drift-agent", ["section03"]), ("coordinator", ["section03"]),
])
def test_each_service_downloads_the_files_it_reads(name: str, files: list[str]) -> None:
    pod = _pod(name)
    init = pod["initContainers"][0]

    assert init["command"] == ["python", "/opt/edai2/cache-init.py", *files]
    assert init["env"][0]["valueFrom"]["configMapKeyRef"] == {"name": "edai2-release-inputs", "key": "bucket_name"}
    assert _env(name)["EDAI2_SECTION03_MANIFEST"]["value"] == "/models/section03/section03_manifest.json"
    assert {"name": "model-cache", "mountPath": "/models"} in pod["containers"][0]["volumeMounts"]


def test_the_drift_service_activates_section_03_before_it_starts() -> None:
    init = _pod("drift-agent")["initContainers"]

    assert [item["name"] for item in init] == ["cache-init", "section03-activation"]
    activation = init[1]
    assert activation["image"] == "registry.test/service:abc"
    assert activation["command"] == [
        "python", "scripts/feast/load_section03.py", "--manifest", "/models/section03/section03_manifest.json",
        "--strict", "--activate", "--adapter-factory",
        "vina_bim_shop.llm.adapters.section03_activation:create_adapter"]
    assert {item["name"] for item in activation["env"]} == set(_env("drift-agent"))
    assert not [key for key in _render("drift-agent") if key[0] == "Job"]


@pytest.mark.parametrize("name", ["retrieval-agent", "drift-agent", *WRITERS])
def test_every_feast_client_can_reach_both_stores(name: str) -> None:
    assert {"EDAI2_POSTGRES_DSN", "EDAI2_RAG_POSTGRES_HOST", "EDAI2_RAG_POSTGRES_PASSWORD",
            "EDAI2_VALKEY_URL", "EDAI2_FEAST_REPO"} <= set(_env(name))


@pytest.mark.parametrize("name", WRITERS)
def test_each_writer_knows_its_broker(name: str) -> None:
    assert _env(name)["EDAI2_KAFKA_BOOTSTRAP_SERVERS"]["value"] == "redpanda.edai2.svc.cluster.local:9093"


def test_the_chat_waits_long_enough_for_the_slow_model() -> None:
    assert _env("coordinator")["EDAI2_CHAT_DEADLINE_SECONDS"]["value"] == "300"


def test_each_agent_uses_its_own_workers_and_only_one_variant_changes_the_settings() -> None:
    agents = {key[1]: item["spec"] for name in SERVICES for key, item in _render(name).items() if key[0] == "SandboxAgent"}

    assert {name: spec["substrate"]["workerPoolRef"]["name"] for name, spec in agents.items()} == {
        "support": "edai2-retrieval", "drift": "edai2-drift", "coordinator-v1-primary": "edai2-coordinator",
        "coordinator-v2-primary": "edai2-coordinator", "coordinator-v1-comparison": "edai2-coordinator"}
    first, second, third = (agents[f"coordinator-{name}"]["declarative"] for name in ("v1-primary", "v2-primary", "v1-comparison"))
    assert [item["modelConfig"] for item in (first, second, third)] == [
        "default-model-config", "edai2-agent-experiment", "edai2-comparison"]
    assert first["systemMessage"] == second["systemMessage"] == third["systemMessage"]


def test_each_worker_pool_follows_the_active_requests_of_its_agent() -> None:
    documents = list(yaml.safe_load_all((ROOT / "infra/kagent/edai2/worker-scaling.yaml").read_text(encoding="utf-8")))

    assert len(documents) == 3
    for item in documents:
        agent = item["metadata"]["name"].removeprefix("edai2-")
        spec = item["spec"]
        assert spec["scaleTargetRef"] == {"apiVersion": "ate.dev/v1alpha1", "kind": "WorkerPool", "name": f"edai2-{agent}"}
        assert (spec["minReplicaCount"], spec["maxReplicaCount"]) == (2, 3)
        assert spec["triggers"][0]["metadata"]["query"] == f'sum(edai2_agent_active_requests{{agent="{agent}"}})'


def test_every_secret_comes_from_one_secret_manager_entry_that_terraform_creates() -> None:
    entries = (ROOT / "infra/terraform/modules/secrets/main.tf").read_text(encoding="utf-8")
    store = yaml.safe_load((ROOT / "infra/security/external-secrets/cluster-secret-store.yaml").read_text(encoding="utf-8"))

    assert store["metadata"]["name"] == STORE
    assert store["spec"]["provider"]["gcpsm"]["auth"]["workloadIdentity"]["serviceAccountRef"] == {
        "name": "external-secrets", "namespace": "external-secrets"}
    for (namespace, name), item in _external_secrets().items():
        assert namespace in {"edai2", "kagent"}
        assert item["spec"]["secretStoreRef"] == {"name": STORE, "kind": "ClusterSecretStore"}
        for source in item["spec"]["data"]:
            assert f'"{source["remoteRef"]["key"]}"' in entries, name


def test_agent_keys_carry_the_word_bearer_and_gateway_keys_do_not() -> None:
    secrets = _external_secrets()

    assert all(value.startswith("Bearer {{") for value in secrets["edai2", "kagent-gateway-keys"]["spec"]["target"]["template"]["data"].values())
    gateway = [item for (_, name), item in secrets.items() if name.startswith("gateway-auth-")]
    assert len(gateway) == 5
    assert all("Bearer" not in str(item) for item in gateway)


def test_kagent_reads_its_model_key_and_database_address_in_its_own_namespace() -> None:
    values = yaml.safe_load((HELM / "values/kagent.yaml").read_text(encoding="utf-8"))

    assert _secret_keys("kagent", "kagent-model-route-key") >= {"api-key"}
    assert _secret_keys("kagent", "kagent-postgres") == {"url"}
    assert values["database"]["postgres"]["urlFile"] == "/etc/edai2-database/url"
    assert {"name": "database", "secret": {"secretName": "kagent-postgres"}} in values["controller"]["volumes"]


def test_no_file_keeps_a_value_from_the_old_project() -> None:
    folders = [ROOT / name for name in ("infra", "configs", "containers", "ci", "scripts")]
    old = ("project-a7c45c4e-f589-4b40-b8b", "edai2-data-280de6292ec9", "hashicorp.com", "edai2-vault")
    found = [f"{path.relative_to(ROOT)}: {value}" for folder in folders for path in folder.rglob("*")
             if path.is_file() and path.suffix in {".yaml", ".yml", ".json", ".sh", ".py", ".tf"} and ".terraform" not in path.parts
             for value in old if value in path.read_text(encoding="utf-8")]

    assert not found
