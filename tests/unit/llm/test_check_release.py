"""Release check contracts: known results, the running digest, and the way back."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
import threading
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from vina_bim_shop.llm.indexing import parse_operations_sources


ROOT = Path(__file__).resolve().parents[3]
NEW, OLD = "sha256:" + "b" * 64, "sha256:" + "a" * 64
METRIC, RUNBOOK = "customer-order-frequency", "customer-order-frequency-runbook"
DOCUMENTS = {item.document_id: item.content.strip() for item in parse_operations_sources(ROOT / "data/knowledge/operations")}


@pytest.fixture(scope="module")
def check():
    spec = importlib.util.spec_from_file_location("check_release_under_test", ROOT / "scripts/llm/check_release.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _match(document: str) -> dict:
    content = DOCUMENTS[document]
    return {
        "content": content, "score": 0.7,
        "citation": {
            "chunk_id": "c" * 64, "document_id": document, "category": "runbook", "version": "1.0.0",
            "effective_from": "2026-11-27T00:00:00Z", "effective_to": None,
            "content_sha256": hashlib.sha256(content.encode()).hexdigest(),
        },
    }


SEARCH = {
    "request_id": "28471770-5bf6-5011-8923-eeb4e621a9d0", "index_version": "rag-1",
    "embedding_model": "BAAI/bge-small-en-v1.5", "matches": [_match(RUNBOOK), _match(METRIC)],
    "retrieval_ms": 1.0, "abstained": False, "reason": None,
}
DRIFT = {"psi": 0.120526925411, "population_size": 11966, "peak_monitoring_date": "2026-04-30", "status": "warning"}
CHAT = {
    "route": "combined", "safety_action": "allow", "knowledge_evidence": SEARCH, "drift_evidence": DRIFT,
    "claims": [{"text": "a", "citations": [{"kind": "knowledge"}]}, {"text": "b", "citations": [{"kind": "drift"}]}],
}
RUN = {"index_version": "rag-2", "active": "rag-1", "cases_passed": [True, True], "built": {"c1": "h1"}, "stored": {"c1": "h1"}}


def _agent_reply(output: dict) -> dict:
    return {"result": {"status": {"state": "completed"}, "history": [{"parts": [{
        "kind": "data", "metadata": {"adk_type": "function_response"},
        "data": {"name": "search_ecommerce_knowledge", "id": "call-1", "response": {"output": output}},
    }]}]}}


class FakeCluster:
    """A cluster with one release. Each revision runs one digest and gives its own answers."""

    def __init__(self, check, job: str, *, first_install: bool = False) -> None:
        self.job = check.JOBS[job]
        self.revisions = [] if first_install else [{"revision": 3, "status": "superseded", "digest": OLD}]
        self.revisions.append({"revision": len(self.revisions) and 4 or 1, "status": "deployed", "digest": NEW})
        self.running = {NEW: NEW, OLD: OLD}
        self.api = {NEW: {}, OLD: {}}
        self.rollback_fails = False
        self.calls: list[list[str]] = []
        self.posts: list[tuple] = []
        self.not_ready = 1
        # A changed template keeps its old snapshot until it is deleted and created again.
        self.templates = {name: {"generation": 2, "phase": "Ready"} for name in self.job.templates}

    @property
    def digest(self) -> str:
        return next(item["digest"] for item in reversed(self.revisions) if item["status"] == "deployed")

    def answer(self, name: str, default: object) -> object:
        return copy.deepcopy(self.api[self.digest].get(name, default))

    def helm(self, command: list[str], cwd: Path) -> str:
        self.calls.append(["helm", *command])
        assert command[-2:] == ["--namespace", self.job.release_namespace]
        if command[0] == "list":
            return json.dumps([{"name": self.job.release}] if self.revisions else [])
        if command[0] == "history":
            return json.dumps(self.revisions)
        if command[0] == "uninstall":
            self.revisions = []
            return ""
        assert command[0] == "rollback"
        if self.rollback_fails:
            raise RuntimeError("command helm exited 1")
        target = next(item for item in self.revisions if str(item["revision"]) == command[2])
        for item in self.revisions:
            item["status"] = "superseded"
        self.revisions.append({"revision": self.revisions[-1]["revision"] + 1, "status": "deployed", "digest": target["digest"]})
        return ""

    def kubectl(self, command: list[str], cwd: Path) -> str:
        self.calls.append(["kubectl", *command])
        if command[:2] == ["get", "pods"]:
            image = f"us-central1-docker.pkg.dev/p/r/i@{self.running[self.digest]}"
            return json.dumps({"items": [{"metadata": {"name": "pod"}, "status": {"containerStatuses": [
                {"name": name, "ready": True, "imageID": image} for name in self.job.containers
            ]}}]})
        if command[0] == "exec":
            return self.execute(command)
        if command[:2] == ["get", "actortemplates.ate.dev"]:
            items = [
                {"metadata": {"name": name, "generation": item["generation"], "creationTimestamp": "2026-01-02T00:00:00Z"}, "status": {"phase": item["phase"]}}
                for name, item in {**self.templates, "other-agent": {"generation": 9, "phase": "Ready"}}.items()
            ]
            for item in self.templates.values():
                item["phase"] = "Ready"
            return json.dumps({"items": items})
        if command[:2] == ["get", "secret"]:
            return "2026-01-01T00:00:00Z"  # test_l06_agent_snapshots.py covers newer settings.
        if command[:2] == ["delete", "actortemplates.ate.dev"]:
            self.templates[command[2]] = {"generation": 1, "phase": self.answer("template", "Pending")}
            return ""
        assert command[0] == "rollout"
        return ""

    def execute(self, command: list[str]) -> str:
        code = command[-1]
        if "dags" in command:
            if "trigger" in command:
                self.dag_run = command[command.index("--run-id") + 1]
                self.conf = json.loads(command[command.index("--conf") + 1])
            if "list-runs" in command:
                return "a log line\n" + json.dumps([{"run_id": self.dag_run, "state": self.answer("dag", "success")}])
            return ""
        if "_rag_state(" in code:
            return json.dumps({"active": "rag-1", "manifest": "/data/manifest.json", "manifest_sha256": "f" * 64})
        if "_rag_readback(" in code:
            sources = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (ROOT / "data/knowledge/operations").glob("*.md")}
            return json.dumps({"source_sha256": sources, **RUN, **self.answer("rag", {})})
        assert "_writer_probe(" in code
        default = [[0, 1.0], [2, 1.0], [1, 2.0]] if "'offline'" in code else [[1, 2.0]]
        return "feast log line\n" + json.dumps({"observed": self.answer("writer", default)})

    @contextmanager
    def forward(self, service: str):
        yield f"http://{service}"

    def post(self, url: str, payload: dict, headers: dict | None = None) -> dict:
        self.posts.append((url, payload, headers))
        assert all(item == {"generation": 1, "phase": "Ready"} for item in self.templates.values()), "asked an old snapshot"
        assert self.not_ready < 0, "asked before the service was ready"
        if url.endswith("/v1/retrieval/search"):
            return self.answer("search", SEARCH)
        if url.endswith("/v1/drift/detect"):
            return self.answer("drift", DRIFT)
        if url.endswith("/v1/chat"):
            return self.answer("chat", CHAT)
        assert url == "http://edai2-private-gateway/a2a/specialist/edai2/support/"
        return self.answer("agent", _agent_reply(SEARCH))

    def ready(self, url: str) -> bool:
        assert url.endswith("/readyz")
        self.not_ready -= 1
        return self.not_ready < 0

    def sleep(self, seconds: float) -> None:
        del seconds


@pytest.fixture(autouse=True)
def specialist_key(monkeypatch):
    monkeypatch.setenv("EDAI2_SPECIALIST_A2A_KEY", "Bearer hidden-value")


def _run(check, cluster, *, prior=None, **options) -> dict:
    prior = prior or {"revision": 3, "digest": OLD}
    return check.release_check(cluster.job, cluster, digest=NEW, prior=prior, **options)


def _changed(payload: dict, **changes) -> dict:
    return {**copy.deepcopy(payload), **changes}


def test_every_pipeline_job_has_a_check(check) -> None:
    import yaml

    jobs = yaml.safe_load((ROOT / "ci/jenkins/jobs.yaml").read_text(encoding="utf-8"))["jobs"]
    assert {job["name"] for job in jobs} == set(check.JOBS)


@pytest.mark.parametrize("job", [
    "edai2-rag-index", "edai2-retrieval-agent", "edai2-drift-agent", "edai2-coordinator",
    "edai2-feast-offline-writer", "edai2-feast-online-writer",
])
def test_a_good_release_passes_and_stays(check, job) -> None:
    cluster = FakeCluster(check, job)
    report = _run(check, cluster)
    assert report["status"] == "passed" and report["running_digest"] == NEW
    assert not any(call[:2] in (["helm", "rollback"], ["helm", "uninstall"]) for call in cluster.calls)
    assert "hidden-value" not in json.dumps([report, cluster.calls])


BAD = [
    ("edai2-retrieval-agent", "search", _changed(SEARCH, matches=[_match(RUNBOOK)]), METRIC),
    ("edai2-retrieval-agent", "search", _changed(SEARCH, matches=[{**_match(RUNBOOK), "content": "changed"}, _match(METRIC)]), "hash"),
    ("edai2-retrieval-agent", "agent", _agent_reply(_changed(SEARCH, matches=[_match(METRIC)])), RUNBOOK),
    ("edai2-retrieval-agent", "agent", {"result": {"history": []}}, "agent"),
    ("edai2-drift-agent", "drift", _changed(DRIFT, psi=0.120528), "psi"),
    ("edai2-drift-agent", "drift", _changed(DRIFT, population_size=11965), "population_size"),
    ("edai2-coordinator", "chat", _changed(CHAT, knowledge_evidence=None), "knowledge"),
    ("edai2-coordinator", "chat", {key: value for key, value in CHAT.items() if key != "drift_evidence"}, "drift"),
    ("edai2-coordinator", "chat", _changed(CHAT, claims=CHAT["claims"][:1]), "drift"),
    ("edai2-coordinator", "chat", _changed(CHAT, safety_action="abstain"), "safety_action"),
    ("edai2-feast-offline-writer", "writer", [[0, 1.0], [0, 1.0], [1, 2.0]], "history"),
    ("edai2-feast-online-writer", "writer", [[2, 1.0]], "online"),
    ("edai2-rag-index", "dag", "failed", "rag_index_pipeline"),
    ("edai2-rag-index", "rag", {"active": "rag-2"}, "active index"),
    ("edai2-rag-index", "rag", {"stored": {"c1": "other"}}, "candidate"),
    ("edai2-rag-index", "rag", {"cases_passed": [True, False]}, "search"),
    ("edai2-rag-index", "rag", {"source_sha256": {}}, "documents"),
]


@pytest.mark.parametrize(("job", "name", "answer", "reason"), BAD)
def test_a_wrong_result_restores_and_checks_the_prior_version(check, job, name, answer, reason) -> None:
    cluster = FakeCluster(check, job)
    cluster.api[NEW][name] = answer
    report = _run(check, cluster)
    assert report["status"] == "restored", report
    assert reason in report["failure"]
    assert cluster.digest == OLD
    assert report["restored"] == {**report["restored"], "revision": 5, "running_digest": OLD}
    assert ["kubectl", "rollout", "status", cluster.job.rollouts[0], "--namespace", "edai2", "--timeout", "15m"] in cluster.calls


def test_a_running_digest_other_than_the_built_one_is_rejected(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    cluster.running[NEW] = "sha256:" + "c" * 64
    report = _run(check, cluster)
    assert report["status"] == "restored" and "digest" in report["failure"]


def test_pods_that_run_two_digests_are_rejected(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    pods = json.loads(cluster.kubectl(["get", "pods"], Path(".")))
    second = copy.deepcopy(pods["items"][0])
    second["status"]["containerStatuses"][0]["imageID"] = f"r/i@{OLD}"
    pods["items"].append(second)
    cluster.kubectl = lambda command, cwd: json.dumps(pods)
    with pytest.raises(check.CheckError, match="digest"):
        check.running_digest(cluster.job, cluster)
    second["metadata"]["deletionTimestamp"] = "2026-12-26T00:00:00Z"
    assert check.running_digest(cluster.job, cluster) == NEW
    pods["items"][0]["status"]["containerStatuses"][0]["ready"] = False
    with pytest.raises(check.CheckError, match="ready"):
        check.running_digest(cluster.job, cluster)


@pytest.mark.parametrize("breakage", ["rollback", "answer", "digest", "unknown digest"])
def test_a_failed_way_back_is_reported_as_failed(check, breakage) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    cluster.api[NEW]["drift"] = _changed(DRIFT, psi=0.5)
    prior = {"revision": 3, "digest": OLD}
    if breakage == "rollback":
        cluster.rollback_fails = True
    elif breakage == "answer":
        cluster.api[OLD]["drift"] = _changed(DRIFT, psi=0.5)
    elif breakage == "digest":
        cluster.running[OLD] = NEW
    else:
        prior["digest"] = None
    report = _run(check, cluster, prior=prior)
    assert report["status"] == "restore_failed"
    assert "psi" in report["failure"] and report["restore_failure"]


def test_a_failed_first_install_is_removed_and_reported(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent", first_install=True)
    cluster.api[NEW]["drift"] = _changed(DRIFT, psi=0.5)
    report = _run(check, cluster, prior={"revision": None, "digest": None})
    assert report["status"] == "removed_first_install"
    assert cluster.revisions == []
    assert not any(call[:2] == ["helm", "rollback"] for call in cluster.calls)


def test_a_failed_deploy_goes_straight_to_the_way_back(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    report = _run(check, cluster, deploy_failed=True)
    assert report["status"] == "restored"
    assert [call[1] for call in cluster.calls if call[0] == "helm"][0] == "rollback"
    assert len(cluster.posts) == 1, "only the restored version is checked"


def test_an_unexpected_error_still_restores_and_hides_its_text(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    answer = cluster.post

    def post(url, payload, headers=None):
        if cluster.digest == NEW:
            raise KeyError("hidden-value")
        return answer(url, payload, headers)

    cluster.post = post
    report = _run(check, cluster)
    assert report["status"] == "restored" and report["failure"] == "KeyError"


def test_the_rag_check_never_asks_for_promotion(check) -> None:
    cluster = FakeCluster(check, "edai2-rag-index")
    assert _run(check, cluster)["status"] == "passed"
    assert cluster.conf["promote"] is False
    assert "expected_index_version" not in cluster.conf


@pytest.mark.parametrize(("job", "templates"), [
    ("edai2-retrieval-agent", ["support"]), ("edai2-drift-agent", ["drift"]),
    ("edai2-coordinator", ["coordinator-v1-primary", "coordinator-v2-primary", "coordinator-v1-comparison"]),
])
def test_changed_agent_snapshots_are_renewed_after_deploy_and_after_restore(check, job, templates) -> None:
    cluster = FakeCluster(check, job)
    name = {"edai2-retrieval-agent": "search", "edai2-drift-agent": "drift", "edai2-coordinator": "chat"}[job]
    cluster.api[NEW][name] = {"claims": []}
    helm = cluster.helm

    def rollback_changes_the_agents(command, cwd):
        if command[0] == "rollback":
            for item in cluster.templates.values():
                item["generation"] = 2
        return helm(command, cwd)

    cluster.helm = rollback_changes_the_agents
    assert _run(check, cluster)["status"] == "restored"
    deleted = [call[3] for call in cluster.calls if call[:2] == ["kubectl", "delete"]]
    assert deleted == templates * 2


def test_an_unchanged_agent_snapshot_is_kept(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    cluster.templates["drift"]["generation"] = 1
    assert _run(check, cluster)["status"] == "passed"
    assert not any(call[:2] == ["kubectl", "delete"] for call in cluster.calls)


def test_an_agent_without_a_ready_snapshot_fails(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    cluster.templates = {}
    report = _run(check, cluster)
    assert report["status"] == "restore_failed" and "snapshot" in report["failure"]


def test_a_service_that_never_gets_ready_fails(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    cluster.not_ready = 10**6
    assert "ready" in _run(check, cluster)["failure"]


def test_prior_version_is_the_last_deployed_one(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    cluster.revisions.append({"revision": 5, "status": "failed", "digest": OLD})
    assert check.prior_version(cluster.job, cluster) == {"revision": 4, "digest": NEW}
    empty = FakeCluster(check, "edai2-drift-agent", first_install=True)
    empty.revisions = []
    assert check.prior_version(empty.job, empty) == {"revision": None, "digest": None}


def test_the_rag_job_never_installs_or_removes_airflow(check) -> None:
    cluster = FakeCluster(check, "edai2-rag-index")
    cluster.revisions = []
    with pytest.raises(check.CheckError, match="Airflow"):
        check.prior_version(cluster.job, cluster)


def test_an_unreadable_release_list_stops_before_any_change(check) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")

    def helm(command, cwd):
        raise RuntimeError("command helm exited 1")

    cluster.helm = helm
    with pytest.raises(RuntimeError):
        check.prior_version(cluster.job, cluster)


def test_cli_exit_code_and_report(check, tmp_path, monkeypatch, capsys) -> None:
    cluster = FakeCluster(check, "edai2-drift-agent")
    monkeypatch.setattr(check, "connect", lambda kubeconfig, context: cluster)
    prior, output = tmp_path / "prior.json", tmp_path / "check.json"
    prior.write_text(json.dumps({"revision": 3, "digest": OLD}), encoding="utf-8")
    command = ["--job", "edai2-drift-agent", "--digest", NEW, "--prior", str(prior), "--output", str(output),
               "--kubeconfig", "kubeconfig", "--context", "edai2-gke"]
    assert check.main(command) == 0
    cluster.api[NEW]["drift"] = _changed(DRIFT, psi=0.5)
    assert check.main(command) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "restored"
    assert "restored" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        check.main([*command[:3], "latest", *command[4:]])


def test_expected_hashes_follow_the_approved_documents(check) -> None:
    for document, digest in check.PASSAGES.items():
        assert hashlib.sha256(DOCUMENTS[document].encode()).hexdigest() == digest


def test_http_errors_name_the_path_and_never_the_body(check) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200 if self.path == "/readyz" else 503)
            self.end_headers()

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200 if self.path == "/good" else 409)
            self.end_headers()
            self.wfile.write(b'{"answer": "hidden-value"}')

        def log_message(self, *arguments) -> None:
            return None

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        assert check._ready(f"{url}/readyz") and not check._ready(f"{url}/other")
        assert check._post(f"{url}/good", {}) == {"answer": "hidden-value"}
        with pytest.raises(check.CheckError, match="^/bad returned HTTP 409$"):
            check._post(f"{url}/bad", {})
    finally:
        server.shutdown()
        server.server_close()
    assert not check._ready(f"{url}/readyz")


def test_a_missing_agent_key_fails_the_check(check, monkeypatch) -> None:
    monkeypatch.delenv("EDAI2_SPECIALIST_A2A_KEY")
    assert "EDAI2_SPECIALIST_A2A_KEY" in _run(check, FakeCluster(check, "edai2-retrieval-agent"))["failure"]


class FakeStores:
    """Kafka, PostgreSQL and Feast as the writer pod sees them."""

    def __init__(self, monkeypatch) -> None:
        self.events: list[dict] = []
        kafka, postgres, feast = ModuleType("confluent_kafka"), ModuleType("psycopg"), ModuleType("feast")
        kafka.Producer = lambda settings: self
        postgres.connect = lambda dsn, autocommit: self
        feast.FeatureStore = lambda repo_path: self
        for module in (kafka, postgres, feast):
            monkeypatch.setitem(sys.modules, module.__name__, module)
        for name in ("EDAI2_KAFKA_BOOTSTRAP_SERVERS", "EDAI2_POSTGRES_DSN", "EDAI2_FEAST_REPO"):
            monkeypatch.setenv(name, "hidden-value")
        self.saves = True

    def produce(self, topic, *, key, value) -> None:
        assert topic == "customer_feature_updates.v1"
        self.events.append(json.loads(value))

    def flush(self, seconds) -> int:
        return 0

    def __enter__(self):
        return self

    def __exit__(self, *error) -> None:
        return None

    def execute(self, statement, values):
        if "edai2_feature_dedup" in statement:
            return SimpleNamespace(fetchone=lambda: (len(values[1]) if self.saves else 2,))
        customer, name, moment = values
        known = [item for item in self.events if item["id"] == customer and item["feature_name"] == name
                 and datetime.fromisoformat(item["event_timestamp"]) <= moment]
        latest = max(known, key=lambda item: item["event_timestamp"])
        return SimpleNamespace(fetchone=lambda: (latest["event_id"], float(latest["feature_value"])))

    def get_online_features(self, *, features, entity_rows):
        latest = max(self.events, key=lambda item: item["event_timestamp"])
        return SimpleNamespace(to_dict=lambda: {"event_id": [latest["event_id"]], "feature_value": [float(latest["feature_value"])]})


@pytest.mark.parametrize(("destination", "expected"), [("offline", [[0, 1.0], [2, 1.0], [1, 2.0]]), ("online", [[1, 2.0]])])
def test_writer_probe_runs_alone_in_the_pod(check, monkeypatch, capsys, destination, expected) -> None:
    from vina_bim_shop.llm.streaming.offline_writer import _valid_event

    stores = FakeStores(monkeypatch)
    exec(check.pod_code(check._writer_probe, destination, "run-1", check.TEST_CUSTOMER, 5), {})
    assert json.loads(capsys.readouterr().out) == {"observed": expected}
    assert [event["feature_value"] for event in stores.events] == [1, 2, 1]
    first, second, late = (event["event_timestamp"] for event in stores.events)
    assert first < late < second
    assert all(_valid_event(event) and event["id"] == check.TEST_CUSTOMER for event in stores.events)


def test_writer_probe_fails_when_the_writer_does_not_save(check, monkeypatch) -> None:
    FakeStores(monkeypatch).saves = False
    with pytest.raises(TimeoutError):
        check._writer_probe("offline", "run-1", check.TEST_CUSTOMER, 0)
