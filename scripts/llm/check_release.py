"""Check one deployed release against known results. Restore the version before it when a check fails.

The checks run on the Jenkins VM. They reach a service through a kubectl port-forward. Checks that
need Kafka, PostgreSQL or Feast run inside the pod, which already holds those logins.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
NAMESPACE = "edai2"
HERE = Path(".")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")

METRIC, RUNBOOK = "customer-order-frequency", "customer-order-frequency-runbook"
# The hash of each approved passage. A test compares them with data/knowledge/operations.
PASSAGES = {
    METRIC: "19db7af63cc88389dff6e1d01106f31646745c5e080d29eb20e902a4db4c5876",
    RUNBOOK: "716b7a8095dc5b1425705e671dfcab7a5e1c8948e85767e149bb5742aeb8d392",
}
KNOWLEDGE_QUESTION = "What counts as customer order frequency, and which runbook should I use?"
COMBINED_QUESTION = "Explain what counts, then check April 11–30, 2026."
DRIFT_REQUEST = {
    "baseline_window": {"start": "2026-04-04T00:00:00Z", "end": "2026-04-11T00:00:00Z"},
    "candidate_window": {"start": "2026-04-11T00:00:00Z", "end": "2026-05-01T00:00:00Z"},
}
DRIFT_RESULT = {"psi": 0.120527, "population_size": 11966, "peak_monitoring_date": "2026-04-30", "status": "warning"}
# No real customer has this ID. Only release checks write it.
TEST_CUSTOMER = "CUS-RELEASE-CHECK"
# Each entry is [event number, value]. Event 2 is the late one.
OFFLINE_HISTORY = [[0, 1.0], [2, 1.0], [1, 2.0]]
ONLINE_VALUE = [[1, 2.0]]


class CheckError(ValueError):
    """A release check failed. The message is safe to print."""


def _require(condition: object, message: str) -> None:
    if not condition:
        raise CheckError(message)


def _sibling(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"release_{name}", Path(__file__).resolve().parent / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@dataclass(frozen=True)
class Cluster:
    """Everything a check may touch, so tests can replace it."""

    kubectl: Callable[[list[str], Path], str]
    helm: Callable[[list[str], Path], str]
    forward: Callable[[str], Any]
    post: Callable[..., dict]
    ready: Callable[[str], bool]
    sleep: Callable[[float], None] = time.sleep


@dataclass(frozen=True)
class Job:
    release: str
    selector: str
    containers: tuple[str, ...]
    rollouts: tuple[str, ...]
    check: Callable[[Cluster, bool], dict]
    templates: tuple[str, ...] = ()
    release_namespace: str = "default"
    owns_release: bool = True


def _post(url: str, payload: dict, headers: dict | None = None) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **(headers or {})},
    )
    timeout = float(os.environ.get("EDAI2_CHECK_TIMEOUT_SECONDS", "600"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise CheckError(f"{urllib.parse.urlsplit(url).path} returned HTTP {error.code}") from None


def _ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=30):
            return True
    except OSError:  # HTTP errors and refused connections are both OSError.
        return False


def connect(kubeconfig: Path, context: str) -> Cluster:
    live = _sibling("live_runner")
    base = live._kubectl_base(kubeconfig, context)

    @contextmanager
    def forward(service: str) -> Iterator[str]:
        process = subprocess.Popen(
            [*base, "--namespace", NAMESPACE, "port-forward", f"service/{service}", ":8080"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        try:
            assert process.stdout is not None
            port = re.search(r"127\.0\.0\.1:(\d+)", process.stdout.readline())
            _require(port, f"cannot reach service {service}")
            yield f"http://127.0.0.1:{port[1]}"
        finally:
            process.terminate()
            process.wait(10)

    return Cluster(live.kubectl_runner(kubeconfig, context), live.helm_runner(kubeconfig, context), forward, _post, _ready)


# Checks. Each one returns facts for the report and raises when a known result is missing.

def _passages(search: dict | None, documents: Sequence[str]) -> dict[str, str]:
    """Hash every passage again, then compare the named documents with the approved hashes."""

    found = set()
    for match in (search or {}).get("matches") or []:
        citation = match["citation"]
        digest = hashlib.sha256(match["content"].encode()).hexdigest()
        _require(digest == citation["content_sha256"], f"the passage of {citation['document_id']} does not match its hash")
        found.add((citation["document_id"], digest))
    for document in documents:
        _require((document, PASSAGES[document]) in found, f"the approved knowledge passage of {document} is missing")
    return {document: PASSAGES[document] for document in documents}


def _drift(result: dict | None) -> dict:
    _require(result, "the drift part is missing")
    seen = {**result, "psi": round(result.get("psi", 0), 6)}
    for name, expected in DRIFT_RESULT.items():
        _require(seen.get(name) == expected, f"drift {name} is not {expected}")
    return dict(DRIFT_RESULT)


def _agent_search(reply: dict) -> dict:
    """Read the original tool reply from the agent's task. The agent's own words are not evidence."""

    from vina_bim_shop.llm.adapters.kagent import _data_parts, _metadata, _tool_result

    for part in _data_parts(reply.get("result") or {}):
        if _metadata(part, "type") == "function_response" and part["data"].get("name") == "search_ecommerce_knowledge":
            search = _tool_result(part["data"])[1]
            if search is not None:
                return search.model_dump(mode="json")
    raise CheckError("the retrieval agent returned no search result")


@contextmanager
def _service_url(cluster: Cluster, service: str) -> Iterator[str]:
    """Reach a service and wait until it is ready. The first call after a start can fail while it warms up."""

    for _ in range(30):
        with cluster.forward(service) as url:
            if cluster.ready(f"{url}/readyz"):
                yield url
                return
        cluster.sleep(10)
    raise CheckError(f"{service} did not get ready in 5 minutes")


def check_retrieval(cluster: Cluster, restored: bool) -> dict:
    del restored
    documents = (METRIC, RUNBOOK)
    with _service_url(cluster, "retrieval-agent") as url:
        api = _passages(cluster.post(f"{url}/v1/retrieval/search", {"query": KNOWLEDGE_QUESTION}), documents)
    session, message = f"release-check-{uuid4()}", str(uuid4())
    payload = {
        "jsonrpc": "2.0", "id": message, "method": "message/send",
        "params": {
            "message": {"kind": "message", "role": "user", "messageId": message, "contextId": session,
                        "parts": [{"kind": "text", "text": KNOWLEDGE_QUESTION}]},
            "configuration": {"blocking": True},
        },
    }
    key = os.environ.get("EDAI2_SPECIALIST_A2A_KEY")
    _require(key, "EDAI2_SPECIALIST_A2A_KEY is not set")
    # The gateway names the agent's session after the parent session, as it does for the coordinator.
    headers = {
        "Authorization": key, "X-User-Id": "edai2-release-check",
        "x-kagent-parent-context-id": session,
    }
    with cluster.forward("edai2-private-gateway") as url:
        reply = cluster.post(f"{url}/a2a/specialist/edai2/support/", payload, headers)
    return {"api": api, "agent": _passages(_agent_search(reply), documents)}


def check_drift(cluster: Cluster, restored: bool) -> dict:
    del restored
    with _service_url(cluster, "drift-agent") as url:
        return _drift(cluster.post(f"{url}/v1/drift/detect", DRIFT_REQUEST))


def check_coordinator(cluster: Cluster, restored: bool) -> dict:
    del restored
    with _service_url(cluster, "coordinator") as url:
        answer = cluster.post(f"{url}/v1/chat", {"session_id": str(uuid4()), "message": COMBINED_QUESTION})
    for name, expected in (("route", "combined"), ("safety_action", "allow")):
        _require(answer.get(name) == expected, f"chat {name} is not {expected}")
    cited = {citation["kind"] for claim in answer["claims"] for citation in claim["citations"]}
    for part in ("knowledge", "drift"):
        _require(part in cited, f"the answer has no verified {part} part")
    return {"knowledge": _passages(answer.get("knowledge_evidence"), (METRIC,)), "drift": _drift(answer.get("drift_evidence"))}


def _writer_probe(destination: str, run: str, customer: str, wait_seconds: float) -> None:
    """Runs inside the writer pod. Send 1, 2, then a late 1, and read what the writer saved."""

    import hashlib
    import json
    import os
    import time
    from datetime import UTC, datetime, timedelta

    import psycopg
    from confluent_kafka import Producer

    start = datetime.now(UTC) - timedelta(minutes=2)
    events = [
        {
            "event_id": hashlib.sha256(f"{run}:{number}".encode()).hexdigest(),
            "manifest_sha256": hashlib.sha256(b"release-check").hexdigest(), "id": customer,
            "event_timestamp": (start + timedelta(seconds=offset)).isoformat(), "feature_name": "release_check",
            "feature_value": value, "source_version": "release-check",
        }
        for number, (offset, value) in enumerate(((0, 1), (60, 2), (30, 1)))
    ]
    numbers = {event["event_id"]: number for number, event in enumerate(events)}
    producer = Producer({"bootstrap.servers": os.environ["EDAI2_KAFKA_BOOTSTRAP_SERVERS"], "enable.idempotence": True})
    for event in events:
        producer.produce("customer_feature_updates.v1", key=customer, value=json.dumps(event))
    if producer.flush(30):
        raise TimeoutError("Kafka did not confirm the events")
    with psycopg.connect(os.environ["EDAI2_POSTGRES_DSN"], autocommit=True) as connection:
        deadline = time.monotonic() + wait_seconds
        while connection.execute(
            "SELECT count(*) FROM edai2_feature_dedup WHERE consumer_group = %s AND event_id = ANY(%s)",
            (f"edai2-feast-{destination}-writer-v1", list(numbers)),
        ).fetchone()[0] < len(events):
            if time.monotonic() >= deadline:
                raise TimeoutError("the writer did not save the events")
            time.sleep(2)
        if destination == "offline":
            rows = [
                connection.execute(
                    "SELECT event_id, feature_value FROM edai2_customer_feature_update "
                    "WHERE id = %s AND feature_name = %s AND event_timestamp <= %s ORDER BY event_timestamp DESC LIMIT 1",
                    (customer, "release_check", start + timedelta(seconds=offset)),
                ).fetchone()
                for offset in (0, 30, 60)
            ]
        else:
            from feast import FeatureStore

            found = FeatureStore(repo_path=os.environ["EDAI2_FEAST_REPO"]).get_online_features(
                features=["customer_feature_updates:event_id", "customer_feature_updates:feature_value"],
                entity_rows=[{"id": customer, "feature_name": "release_check"}],
            ).to_dict()
            rows = [(found["event_id"][0], found["feature_value"][0])]
    print(json.dumps({"observed": [[numbers.get(event_id), value] for event_id, value in rows]}))


def pod_code(function: Callable[..., None], *arguments: object) -> str:
    """Send a function's own source, so an older image can run the same check."""

    return f"{inspect.getsource(function)}\n{function.__name__}(*{arguments!r})\n"


def _run_in_pod(cluster: Cluster, target: str, container: str, function: Callable[..., None], *arguments: object) -> dict:
    output = cluster.kubectl(
        ["exec", target, "--namespace", NAMESPACE, "--container", container, "--", "python", "-c", pod_code(function, *arguments)],
        HERE,
    )
    return json.loads(output.strip().splitlines()[-1])


def _check_writer(destination: str, expected: list, problem: str) -> Callable[[Cluster, bool], dict]:
    def check(cluster: Cluster, restored: bool) -> dict:
        del restored
        observed = _run_in_pod(
            cluster, f"deployment/feast-{destination}-writer", "worker", _writer_probe,
            destination, str(uuid4()), TEST_CUSTOMER, 180,
        )["observed"]
        _require(observed == expected, problem)
        return {"customer": TEST_CUSTOMER, "observed": observed}

    return check


def _rag_state() -> None:
    """Runs inside the Airflow worker. Read the active index and the approved Section 03 manifest."""

    import asyncio
    import json
    import os
    from pathlib import Path

    from vina_bim_shop.llm.adapters.operations_rag import OperationsStore, verified_bundle

    manifest = os.environ["EDAI2_SECTION03_MANIFEST"]
    print(json.dumps({
        "active": asyncio.run(OperationsStore.from_environment().active_version()),
        "manifest": manifest, "manifest_sha256": verified_bundle(Path(manifest)).manifest_sha256,
    }))


def _rag_readback(root: str, manifest: str) -> None:
    """Runs inside the Airflow worker. Read the candidate again from PostgreSQL and Feast."""

    import asyncio
    import json
    from pathlib import Path

    from vina_bim_shop.orchestration.operations_rag_runtime import readback

    report = json.loads(Path(root, "build-report.json").read_text(encoding="utf-8"))
    stored = asyncio.run(readback(report["index_version"], Path(manifest), None, Path(root, "readback.json")))
    print(json.dumps({
        "index_version": report["index_version"], "active": stored["active_index_version"],
        "source_sha256": report["source_sha256"], "built": report["chunk_content_sha256"],
        "stored": {chunk["chunk_id"]: chunk["content_sha256"] for chunk in stored["chunks"]},
        "cases_passed": [case["passed"] for case in stored["cases"]],
    }))


def _wait_for_dag(cluster: Cluster, airflow: list[str], run: str) -> None:
    for _ in range(120):
        output = cluster.kubectl([*airflow, "list-runs", "--dag-id", "rag_index_pipeline", "--output", "json"], HERE)
        runs = json.loads(next(line for line in reversed(output.splitlines()) if line.startswith("[")))
        state = next((item["state"] for item in runs if item["run_id"] == run), None)
        if state == "success":
            return
        _require(state != "failed", "rag_index_pipeline failed")
        cluster.sleep(15)
    raise CheckError("rag_index_pipeline did not finish in 30 minutes")


def check_rag(cluster: Cluster, restored: bool) -> dict:
    worker = ("statefulset/airflow-worker", "worker")
    before = _run_in_pod(cluster, *worker, _rag_state)
    run = f"release-check-{uuid4()}"
    # The log volume is the only storage that every task and the readback share.
    root = f"/opt/airflow/logs/release-check/{run}"
    conf = {
        "source_root": "/opt/vina-bim-shop/data/knowledge/operations", "section03_manifest": before["manifest"],
        "section03_manifest_sha256": before["manifest_sha256"], "handoff_root": f"{root}/handoffs",
        "evidence_root": root, "promote": False,
    }
    airflow = ["exec", "deployment/airflow-scheduler", "--namespace", NAMESPACE, "--container", "scheduler", "--", "airflow", "dags"]
    cluster.kubectl([*airflow, "unpause", "rag_index_pipeline"], HERE)
    cluster.kubectl([*airflow, "trigger", "rag_index_pipeline", "--run-id", run, "--conf", json.dumps(conf)], HERE)
    _wait_for_dag(cluster, airflow, run)
    candidate = _run_in_pod(cluster, *worker, _rag_readback, root, before["manifest"])
    _require(candidate["active"] == before["active"], "the active index changed")
    _require(candidate["built"] and candidate["stored"] == candidate["built"], "the stored candidate differs from the build report")
    _require(candidate["cases_passed"] and all(candidate["cases_passed"]), "a cited search failed on the candidate")
    # An older image may hold older documents, so only the new one must match this checkout.
    documents = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROOT / "data/knowledge/operations").glob("*.md")
    }
    _require(restored or candidate["source_sha256"] == documents, "the candidate was not built from this commit's documents")
    return {"run_id": run, "index_version": candidate["index_version"], "active_index_version": candidate["active"],
            "chunks": len(candidate["stored"]), "promoted": False}


def _service(
    name: str, workload: str, container: str, check: Callable[[Cluster, bool], dict], templates: tuple[str, ...] = (),
) -> Job:
    return Job(name, f"app.kubernetes.io/name={workload}", (container,), (f"deployment/{workload}",), check, templates)


JOBS = {
    "edai2-rag-index": Job(
        "airflow", "release=airflow", ("scheduler", "webserver", "triggerer", "worker"),
        ("deployment/airflow-scheduler", "deployment/airflow-webserver", "statefulset/airflow-triggerer", "statefulset/airflow-worker"),
        check_rag, release_namespace=NAMESPACE, owns_release=False,
    ),
    "edai2-retrieval-agent": _service("edai2-retrieval-agent", "retrieval-agent", "service", check_retrieval, ("support",)),
    "edai2-drift-agent": _service("edai2-drift-agent", "drift-agent", "service", check_drift, ("drift",)),
    "edai2-coordinator": _service(
        "edai2-coordinator", "coordinator", "service", check_coordinator,
        ("coordinator-v1-primary", "coordinator-v2-primary", "coordinator-v1-comparison"),
    ),
    "edai2-feast-offline-writer": _service(
        "edai2-feast-offline-writer", "feast-offline-writer", "worker",
        _check_writer("offline", OFFLINE_HISTORY, "the offline point-in-time history is wrong"),
    ),
    "edai2-feast-online-writer": _service(
        "edai2-feast-online-writer", "feast-online-writer", "worker",
        _check_writer("online", ONLINE_VALUE, "the online store does not return the newest value"),
    ),
}


def running_digest(job: Job, cluster: Cluster) -> str:
    """Return the one digest that every ready container of this release runs."""

    pods = json.loads(cluster.kubectl(["get", "pods", "--namespace", NAMESPACE, "--selector", job.selector, "--output", "json"], HERE))
    ready = [
        (status["name"], status["imageID"].rpartition("@")[2])
        for pod in pods["items"] if "deletionTimestamp" not in pod["metadata"]
        for status in pod["status"].get("containerStatuses") or []
        if status["name"] in job.containers and status["ready"]
    ]
    _require({name for name, _ in ready} == set(job.containers), "a container of the release is not ready")
    digests = {digest for _, digest in ready}
    _require(len(digests) == 1, "the pods run more than one image digest")
    return digests.pop()


def _helm(job: Job, cluster: Cluster) -> Callable[[list[str], Path], str]:
    return lambda command, cwd: cluster.helm([*command, "--namespace", job.release_namespace], cwd)


def _installed(job: Job, cluster: Cluster) -> bool:
    """Ask for a list. An unreadable cluster raises here and never looks like a first install."""

    command = ["list", "--deployed", "--failed", "--pending", "--filter", f"^{job.release}$", "--output", "json"]
    return bool(json.loads(_helm(job, cluster)(command, HERE)))


def prior_version(job: Job, cluster: Cluster) -> dict:
    """Record the deployed revision and its digest before the new version starts."""

    revision = None
    if _installed(job, cluster):
        history = _sibling("smoke_release")._helm_history(_helm(job, cluster), job.release, HERE)
        revision = max((item["revision"] for item in history if item["status"] == "deployed"), default=None)
    if revision is None:
        _require(job.owns_release, "Airflow must be installed before this job. It is a platform release")
        return {"revision": None, "digest": None}
    try:
        digest = running_digest(job, cluster)
    except CheckError:
        # A broken version can still be replaced. It cannot be proven after a restore.
        digest = None
    return {"revision": revision, "digest": digest}


def _renew_snapshots(job: Job, cluster: Cluster) -> None:
    """Make the agents start with their current settings."""

    if not job.templates:
        return
    try:
        _sibling("agent_snapshots").renew(
            lambda command: cluster.kubectl([*command, "--namespace", NAMESPACE], HERE), job.templates, sleep=cluster.sleep)
    except TimeoutError as error:
        raise CheckError(str(error)) from error


def _verify(job: Job, cluster: Cluster, digest: str | None, *, restored: bool) -> dict:
    running = running_digest(job, cluster)
    _require(running == digest, f"the running digest {running} is not the expected {digest}")
    _renew_snapshots(job, cluster)
    return {"running_digest": running, "result": job.check(cluster, restored)}


def _describe(error: Exception) -> str:
    """Keep the text of our own errors only. Another error's text may hold private data."""

    known = isinstance(error, CheckError) or re.fullmatch(r"command \w+ exited -?\d+", str(error))
    return str(error) if known else type(error).__name__


def _go_back(job: Job, cluster: Cluster, prior: dict) -> dict:
    helm = _helm(job, cluster)
    if prior["revision"] is None:
        helm(["uninstall", job.release, "--ignore-not-found", "--wait"], HERE)
        _require(not _installed(job, cluster), "the first install is still there")
        return {"status": "removed_first_install"}
    revision = _sibling("smoke_release").restore_revision(
        helm=helm, kubectl=cluster.kubectl, release=job.release, revision=prior["revision"],
        namespace=NAMESPACE, rollouts=job.rollouts,
    )
    return {"status": "restored", "restored": {"revision": revision, **_verify(job, cluster, prior["digest"], restored=True)}}


def release_check(job: Job, cluster: Cluster, *, digest: str, prior: dict, deploy_failed: bool = False) -> dict:
    """Check the new version. On any failure go back, check again, and report both results."""

    report: dict = {"release": job.release, "expected_digest": digest, "prior": prior}
    try:
        _require(not deploy_failed, "Helm did not deploy the new version")
        return {**report, "status": "passed", **_verify(job, cluster, digest, restored=False)}
    except Exception as error:  # Any failure must lead to the way back.
        report["failure"] = _describe(error)
    try:
        return {**report, **_go_back(job, cluster, prior)}
    except Exception as error:
        return {**report, "status": "restore_failed", "restore_failure": _describe(error)}


def _digest(value: str) -> str:
    if not DIGEST.fullmatch(value):
        raise argparse.ArgumentTypeError("a digest has the form sha256:<64 hex digits>")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", required=True, choices=sorted(JOBS))
    parser.add_argument("--prior", type=Path, required=True, help="File that holds the version before this release.")
    parser.add_argument("--kubeconfig", type=Path, required=True)
    parser.add_argument("--context", required=True)
    parser.add_argument("--record-prior", action="store_true", help="Write the --prior file before the deployment.")
    parser.add_argument("--deploy-failed", action="store_true", help="Skip the new version and go back.")
    parser.add_argument("--digest", type=_digest, help="Digest of the image that this job built.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if not args.record_prior and not (args.digest and args.output):
        parser.error("a check needs --digest and --output")
    job, cluster = JOBS[args.job], connect(args.kubeconfig, args.context)
    write = _sibling("smoke_release")._write_evidence
    if args.record_prior:
        write(args.prior, prior_version(job, cluster))
        return 0
    prior = json.loads(args.prior.read_text(encoding="utf-8"))
    report = release_check(job, cluster, digest=args.digest, prior=prior, deploy_failed=args.deploy_failed)
    write(args.output, report)
    print(json.dumps({name: report[name] for name in ("release", "status", "failure", "restore_failure") if name in report}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
