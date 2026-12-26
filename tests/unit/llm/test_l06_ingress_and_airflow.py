"""The public routes, the Jenkins rights in the cluster, and the Airflow release."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
NGINX = "nginx.ingress.kubernetes.io/"
HOSTS = {"chat", "agents", "registry", "metrics", "logs", "traces", "retrieval"}
SPARK = ROOT / "infra/orchestration/airflow/Dockerfile"


def _all(path: str) -> list[dict]:
    return [item for item in yaml.safe_load_all((ROOT / path).read_text(encoding="utf-8")) if item]


def _routes() -> dict[tuple[str, str], tuple[dict, str]]:
    """Map each host and path to its annotations and its Service."""

    found = {}
    for item in _all("infra/ingress/edai2/ingresses.yaml"):
        if item["kind"] == "Ingress":
            for rule in item["spec"]["rules"]:
                for path in rule["http"]["paths"]:
                    service = path["backend"]["service"]
                    key = (rule["host"].split(".")[0], path["path"])
                    assert key not in found, key
                    found[key] = item["metadata"].get("annotations", {}), f"{service['name']}:{service['port']['number']}"
    return found


def test_seven_names_use_one_address_and_one_certificate() -> None:
    certificate = next(item for item in _all("infra/ingress/edai2/ingresses.yaml") if item["kind"] == "Certificate")
    names = {f"{name}.__INGRESS_IP__.sslip.io" for name in HOSTS}

    assert set(certificate["spec"]["dnsNames"]) == names
    assert certificate["spec"]["issuerRef"] == {"name": "__ISSUER__", "kind": "ClusterIssuer"}
    for item in _all("infra/ingress/edai2/ingresses.yaml"):
        if item["kind"] == "Ingress":
            tls = item["spec"]["tls"][0]
            assert tls["secretName"] == certificate["spec"]["secretName"]
            assert {rule["host"] for rule in item["spec"]["rules"]} == set(tls["hosts"]) <= names
    assert {host for host, _ in _routes()} == HOSTS


def test_every_route_needs_a_login() -> None:
    for (host, path), (annotations, service) in _routes().items():
        if service.startswith("grafana:"):
            continue  # Grafana has its own login. A second one would send Grafana the wrong password.
        assert annotations[NGINX + "auth-type"] == "basic", (host, path)
        assert annotations[NGINX + "auth-secret"] == "chat-basic-auth", (host, path)


def test_only_questions_use_up_the_limit() -> None:
    limited = {key for key, (annotations, _) in _routes().items() if NGINX + "limit-rps" in annotations}

    assert limited == {("chat", "/v1/chat"), ("agents", "/a2a/")}
    for key in limited:
        annotations = _routes()[key][0]
        assert (annotations[NGINX + "limit-rps"], annotations[NGINX + "limit-burst-multiplier"]) == ("1", "5")
        assert int(annotations[NGINX + "proxy-read-timeout"]) >= 300


def test_the_chat_and_retrieval_names_expose_only_what_an_analyst_needs() -> None:
    assert {key for key in _routes() if key[0] in {"chat", "retrieval"}} == {
        ("chat", "/"), ("chat", "/v1/chat"), ("retrieval", "/v1/retrieval/search")}


def test_the_controller_keeps_the_real_client_address() -> None:
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/ingress-nginx.yaml").read_text(encoding="utf-8"))
    controller = values["controller"]

    assert controller["service"] == {"type": "LoadBalancer", "externalTrafficPolicy": "Local"}
    assert controller["config"] == {"limit-req-status-code": "429"}
    # The services behind the login must not receive its password.
    assert controller["proxySetHeaders"] == {"Authorization": ""}


def test_the_issuers_have_no_invalid_address() -> None:
    issuers = _all("infra/ingress/edai2/certificate-issuer.yaml")

    assert {item["metadata"]["name"] for item in issuers} == {"edai2-acme-staging", "edai2-acme-production"}
    assert all("email" not in item["spec"]["acme"] for item in issuers)


def test_jenkins_can_change_only_what_its_jobs_need() -> None:
    documents = _all("infra/jenkins/edai2/deploy-rights.yaml")
    bindings = [item for item in documents if item["kind"] == "RoleBinding"]
    roles = {item["metadata"]["namespace"]: item["rules"] for item in documents if item["kind"] == "Role"}

    assert {item["metadata"]["namespace"] for item in bindings} == set(roles) == {"default", "edai2"}
    assert all(item["subjects"] == [{"kind": "User", "name": "__JENKINS_ACCOUNT__", "apiGroup": "rbac.authorization.k8s.io"}] for item in bindings)
    assert not [item for item in documents if item["kind"].startswith("Cluster")]
    assert all("*" not in rule["resources"] + rule["verbs"] for rules in roles.values() for rule in rules)


@pytest.fixture(scope="module")
def airflow() -> dict[tuple[str, str], dict]:
    chart = ROOT / "tmp/l06/charts/airflow-1.16.0.tgz"
    if not chart.is_file():
        pytest.skip("the pinned Airflow chart is not cached")
    text = subprocess.run(
        ["helm", "template", "airflow", str(chart), "-n", "edai2", "-f", str(ROOT / "infra/helm/edai2/values/airflow.yaml"),
         "--set-string", "images.airflow.repository=registry.test/rag", "--set-string", "images.airflow.digest=sha256:" + "a" * 64],
        capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return {(item["kind"], item["metadata"]["name"]): item for item in yaml.safe_load_all(text) if item}


def test_the_airflow_worker_has_everything_the_rag_job_reads(airflow) -> None:
    pod = airflow["StatefulSet", "airflow-worker"]["spec"]["template"]["spec"]
    worker = next(item for item in pod["containers"] if item["name"] == "worker")
    env = {item["name"]: item.get("value") for item in worker["env"]}

    assert {"EDAI2_POSTGRES_DSN", "EDAI2_RAG_POSTGRES_HOST", "EDAI2_RAG_POSTGRES_PASSWORD", "EDAI2_VALKEY_URL"} <= set(env)
    assert env["EDAI2_FEAST_REPO"] == "/opt/vina-bim-shop/infra/feast"
    assert env["EDAI2_SECTION03_MANIFEST"] == "/models/section03/section03_manifest.json"
    assert env["EDAI2_EMBEDDING_MODEL_PATH"] == "/models/embedding/snapshot"
    assert env["EDAI2_DATAHUB_GMS_URL"] == "http://datahub-datahub-gms.edai2.svc.cluster.local:8080"
    assert any(item["mountPath"] == "/models" for item in worker["volumeMounts"])
    cache = next(item for item in pod["initContainers"] if item["name"] == "cache-init")
    assert cache["command"][-2:] == ["embedding", "section03"]
    assert pod["nodeSelector"] == {"edai2.pool": "tools"}


def test_airflow_has_no_default_login_and_reads_its_own_secret_keys(airflow) -> None:
    job = airflow["Job", "airflow-create-user"]["spec"]["template"]["spec"]["containers"][0]

    assert job["args"][-1].endswith('-p "$AIRFLOW_ADMIN_PASSWORD"')
    assert next(item for item in job["env"] if item["name"] == "AIRFLOW_ADMIN_PASSWORD")["valueFrom"]
    secret = next(iter(_all("infra/security/external-secrets/airflow.yaml")))
    keys = {item["secretKey"] for item in secret["spec"]["data"]}
    used = {(item["valueFrom"]["secretKeyRef"]["name"], item["valueFrom"]["secretKeyRef"]["key"])
            for kind in airflow.values() if kind["kind"] in {"Deployment", "StatefulSet", "Job"}
            for container in kind["spec"]["template"]["spec"]["containers"] for item in container.get("env", [])
            if "secretKeyRef" in item.get("valueFrom", {})}
    assert {key for name, key in used if name == "airflow"} <= keys
    assert {name for name, _ in used} <= {"airflow", "postgres", "edai2-postgres-app", "airflow-broker-url", "airflow-redis-password"}


def test_the_rag_image_holds_its_own_dag_and_documents() -> None:
    stage = SPARK.read_text(encoding="utf-8").split("FROM full AS rag")[1].split("\nFROM ")[0]

    assert "COPY infra/orchestration/airflow/dags/rag_index_pipeline.py /opt/airflow/dags/" in stage
    assert "COPY data/knowledge/operations /opt/vina-bim-shop/data/knowledge/operations" in stage
    assert "COPY infra/feast /opt/vina-bim-shop/infra/feast" in stage
