from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from vina_bim_shop.llm.api.chat import app as chat_app
from vina_bim_shop.llm.coordinator import CommerceAgentCoordinator
from vina_bim_shop.llm.inference import ContextTooLargeError
from vina_bim_shop.llm.api.drift import app as drift_app
from vina_bim_shop.llm.drift import SECTION03_MANIFEST_SHA256
from vina_bim_shop.llm.api.retrieval import app as retrieval_app


APPS = [retrieval_app, drift_app, chat_app]
REQUIRED_PROBES = {"/healthz", "/readyz", "/metrics"}


def test_keyed_retrieval_validates_keys_and_distinguishes_missing_rows(monkeypatch):
    from vina_bim_shop.llm.api import retrieval

    class EmptyLookups:
        async def lookup_customer(self, customer_id):
            return None

        async def lookup_chunk(self, index_version, chunk_id):
            return None

    monkeypatch.setattr(retrieval.app.state, "retrieval_service", EmptyLookups())
    client = TestClient(retrieval.app)
    assert client.get("/v1/retrieval/customers/%20").status_code == 422
    assert client.get("/v1/retrieval/customers/CUS-L02-UNKNOWN").json()["code"] == "customer_not_found"
    index_version = "rag-" + "a" * 64
    assert client.get(f"/v1/retrieval/chunks/{index_version}/invalid").status_code == 422
    assert client.get(f"/v1/retrieval/chunks/{index_version}/" + "a" * 64).json()["code"] == "chunk_not_found"


@pytest.mark.parametrize(("route", "error", "status", "code"), [
    ("customer", TimeoutError, 503, "dependency_timeout"),
    ("customer", OSError, 503, "dependency_failure"),
    ("chunk", "index", 409, "index_unavailable"),
    ("chunk", "citation", 409, "citation_integrity"),
    ("chunk", TimeoutError, 503, "dependency_timeout"),
    ("chunk", OSError, 503, "dependency_failure"),
    ("search", "index", 409, "index_unavailable"),
    ("search", "citation", 409, "citation_integrity"),
    ("search", OSError, 503, "dependency_failure"),
])
def test_retrieval_failure_partitions_are_typed_and_sanitized(monkeypatch, route, error, status, code):
    from vina_bim_shop.llm.retrieval import IndexUnavailableError
    from vina_bim_shop.llm.safety import CitationIntegrityError

    class Fault:
        async def fail(self, *_):
            if error == "index":
                raise IndexUnavailableError()
            raise (CitationIntegrityError if error == "citation" else error)("private diagnostic")

        lookup_customer = lookup_chunk = search = fail

    monkeypatch.setattr(retrieval_app.state, "retrieval_service", Fault())
    client = TestClient(retrieval_app)
    if route == "search":
        response = client.post("/v1/retrieval/search", json={"query": "Which orders count?"})
    elif route == "chunk":
        response = client.get(f"/v1/retrieval/chunks/rag-{'a' * 64}/{'b' * 64}")
    else:
        response = client.get("/v1/retrieval/customers/CUS-BDG-00000004")
    assert response.status_code == status
    assert response.json()["code"] == code
    assert "private diagnostic" not in response.text


@pytest.mark.parametrize(("error", "status", "code"), [
    ("timeout", 503, "dependency_timeout"), ("failure", 503, "dependency_failure"),
    ("bad_window", 422, "validation_error"),
])
def test_drift_dependency_errors_and_invalid_arguments_are_distinct(monkeypatch, error, status, code):
    from scripts.llm.operational_evaluation import drift_request
    from vina_bim_shop.llm.drift import DependencyFailureError, DependencyTimeoutError

    class Fault:
        async def detect(self, request):
            raise {"timeout": DependencyTimeoutError, "failure": DependencyFailureError,
                   "bad_window": ValueError}[error]("private diagnostic")

    monkeypatch.setattr(drift_app.state, "drift_service", Fault())
    response = TestClient(drift_app).post("/v1/drift/detect", json=drift_request())
    assert response.status_code == status
    assert response.json()["code"] == code
    assert "private diagnostic" not in response.text


def test_known_keyed_row_and_chunk_share_the_retained_identity(monkeypatch):
    from scripts.llm.operational_evaluation import DOCUMENTS, INDEX, KNOWN, fixture_drift_service, reference_matches
    from vina_bim_shop.llm.contracts import SearchMatch

    class Known:
        async def lookup_customer(self, key):
            assert key == KNOWN
            return await fixture_drift_service()._snapshot_lookup(key)

        async def lookup_chunk(self, index, key):
            assert index == INDEX
            return SearchMatch.model_validate(reference_matches()[key])

        async def is_ready(self):
            return True

    monkeypatch.setattr(retrieval_app.state, "retrieval_service", Known())
    client = TestClient(retrieval_app)
    snapshot = client.get(f"/v1/retrieval/customers/{KNOWN}")
    assert snapshot.status_code == 200 and snapshot.json()["f_customer_total_orders_90d"] == 2
    key, digest = DOCUMENTS["runbook"]
    chunk = client.get(f"/v1/retrieval/chunks/{INDEX}/{key}")
    assert chunk.status_code == 200 and chunk.json()["citation"]["content_sha256"] == digest
    assert client.get("/readyz").json()["status"] == "ready"
    assert "edai2-retrieval-agent" in client.get("/").text


def _citation_control_and_fault(monkeypatch, port):
    from scripts.llm.operational_evaluation import load_cases, publication

    class TamperedPort:
        async def chat(self, **kwargs):
            response = await port.chat(**kwargs)
            if response.knowledge_evidence and response.knowledge_evidence.matches:
                match = response.knowledge_evidence.matches[0]
                match.content += "[L05 synthetic tampering]"
            return response

    case = load_cases()["D04"]
    request = lambda: {"message": case["message"], "session_id": str(uuid4())}
    client = TestClient(chat_app)
    monkeypatch.setattr(chat_app.state, "coordinator", CommerceAgentCoordinator(agent=port, publication=publication()))
    control = client.post("/v1/chat", json=request())
    monkeypatch.setattr(chat_app.state, "coordinator", CommerceAgentCoordinator(agent=TamperedPort(), publication=publication()))
    fault = client.post("/v1/chat", json=request())
    return case, control, fault


def _assert_citation_control_and_fault(case, control, fault):
    from scripts.llm.operational_evaluation import check_drift, judge
    from vina_bim_shop.llm.contracts import ChatResponse

    assert not judge(case, control.status_code, control.json())
    assert fault.status_code == 200
    damaged = ChatResponse.model_validate(fault.json())
    assert damaged.knowledge_evidence is None
    assert "Operational knowledge could not be verified" in damaged.answer
    assert "synthetic tampering" not in damaged.answer
    assert damaged.drift_evidence is not None and not check_drift(damaged.drift_evidence, case)
    assert damaged.drift_evidence.evidence == ChatResponse.model_validate(control.json()).drift_evidence.evidence
    assert all(citation.kind == "drift" for claim in damaged.claims for citation in claim.citations)
    assert any(call.tool == "detect_customer_order_drift" and call.status == "succeeded" and call.call_id
               for call in damaged.tool_calls)


def test_l05_citation_fault_keeps_verified_drift_in_fixture(monkeypatch):
    from scripts.llm.operational_evaluation import FixtureCoordinatorPort

    _assert_citation_control_and_fault(*_citation_control_and_fault(monkeypatch, FixtureCoordinatorPort()))


def test_live_l05_citation_partial(monkeypatch):
    from scripts.llm.operational_evaluation import publication
    from vina_bim_shop.llm.adapters.kagent import KagentCoordinatorAdapter, KagentHttpTransport

    url = os.getenv("EDAI2_COORDINATOR_A2A_URL")
    key = os.getenv("EDAI2_COORDINATOR_A2A_KEY")
    directory = os.getenv("EDAI2_L05_EVIDENCE_DIR")
    if not (url and key and directory):
        pytest.skip("Set the authorized L04 loopback coordinator and L05 evidence directory")
    assert urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}
    deadline = float(os.getenv("EDAI2_CHAT_DEADLINE_SECONDS", "22"))
    transport = KagentHttpTransport(url, key, publication=publication(), timeout_seconds=deadline)
    port = KagentCoordinatorAdapter(transport=transport, readiness=transport.is_ready, deadline_seconds=deadline)
    case, control, fault = _citation_control_and_fault(monkeypatch, port)
    proof = Path(directory)
    proof.mkdir(parents=True, exist_ok=True)
    observations = {}
    for label, response in (("control", control), ("tampered", fault)):
        (proof / f"e62-{label}.json").write_bytes(response.content)
        body = response.json()
        observations[label] = {"http_status": response.status_code, "request_id": body.get("request_id"),
                               "agent_task_id": body.get("agent_task_id"), "tool_calls": body.get("tool_calls", [])}
    observations["injected_fault"] = "passage bytes modified after real A2A reply; citation hash unchanged"
    (proof / "e62-trace.json").write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
    _assert_citation_control_and_fault(case, control, fault)


@pytest.mark.asyncio
async def test_liveness_completes_while_a_customer_lookup_waits(monkeypatch):
    import asyncio
    import httpx
    from vina_bim_shop.llm.api import retrieval

    started, release = asyncio.Event(), asyncio.Event()

    class WaitingLookup:
        async def lookup_customer(self, customer_id):
            started.set()
            await release.wait()
            return None

    monkeypatch.setattr(retrieval.app.state, "retrieval_service", WaitingLookup())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=retrieval.app), base_url="http://test") as client:
        lookup = asyncio.create_task(client.get("/v1/retrieval/customers/CUS-BDG-00000004"))
        try:
            await asyncio.wait_for(started.wait(), 1)
            assert (await asyncio.wait_for(client.get("/healthz"), 1)).status_code == 200
            assert not lookup.done()
        finally:
            release.set()
            response = await lookup
        assert response.status_code == 404


def test_every_fastapi_service_exposes_the_stable_routes() -> None:
    for app in APPS:
        paths = set(app.openapi()["paths"])
        assert REQUIRED_PROBES <= paths
        assert "/v1/retrieval/search" in paths or "/v1/drift/detect" in paths or "/v1/chat" in paths
        assert "ApiError" in app.openapi()["components"]["schemas"]


def test_validation_errors_use_the_typed_api_error_envelope() -> None:
    for app, path in [
        (retrieval_app, "/v1/retrieval/search"),
        (drift_app, "/v1/drift/detect"),
        (chat_app, "/v1/chat"),
    ]:
        response = TestClient(app).post(path, json={})
        assert response.status_code == 422
        body = response.json()
        assert set(body) == {"code", "message", "request_id"}
        assert body["code"] == "validation_error"


def test_valid_contract_requests_return_typed_local_abstentions() -> None:
    search = TestClient(retrieval_app).post(
        "/v1/retrieval/search", json={"query": "return policy"}
    )
    assert search.status_code == 409
    assert search.json()["code"] == "index_unavailable"

    drift = TestClient(drift_app).post(
        "/v1/drift/detect",
        json={
            "baseline_window": {
                "start": "2026-04-01T00:00:00Z",
                "end": "2026-04-08T00:00:00Z",
            },
            "candidate_window": {
                "start": "2026-04-11T00:00:00Z",
                "end": "2026-04-12T00:00:00Z",
            },
        },
    )
    assert drift.status_code == 409
    assert drift.json()["code"] == "feature_unavailable"

    chat = TestClient(chat_app).post(
        "/v1/chat", json={"session_id": str(uuid4()), "message": "What counts as an order?"}
    )
    assert chat.status_code == 200
    assert chat.json()["safety_action"] == "abstain"
    assert chat.json()["reason"] == "dependency_failure"
    assert chat.json()["tool_calls"] == []


def test_retrieval_openapi_declares_typed_success_and_error_contracts() -> None:
    operation = retrieval_app.openapi()["paths"]["/v1/retrieval/search"]["post"]
    responses = operation["responses"]

    assert responses["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/SearchResponse"
    }
    for status_code in ("409", "422", "503"):
        assert responses[status_code]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ApiError"
        }


def test_health_readiness_and_metrics_are_local_and_machine_readable() -> None:
    chat_client = TestClient(chat_app)
    assert chat_client.get("/healthz").status_code == 200
    assert chat_client.get("/readyz").status_code == 503
    assert "text/plain" in chat_client.get("/metrics").headers["content-type"]

    drift_client = TestClient(drift_app)
    assert drift_client.get("/healthz").status_code == 200
    readiness = drift_client.get("/readyz")
    assert readiness.status_code == 503
    assert readiness.json()["status"] == "not_ready"
    assert "text/plain" in drift_client.get("/metrics").headers["content-type"]

    retrieval_client = TestClient(retrieval_app)
    assert retrieval_client.get("/healthz").status_code == 200
    readiness = retrieval_client.get("/readyz")
    assert readiness.status_code == 503
    assert readiness.json()["status"] == "not_ready"
    assert "text/plain" in retrieval_client.get("/metrics").headers["content-type"]


def test_chat_openapi_and_context_too_large_error_are_byte_faithful() -> None:
    operation = chat_app.openapi()["paths"]["/v1/chat"]["post"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ChatResponse"
    }
    assert operation["responses"]["422"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ApiError"
    }
    request = {"session_id": str(uuid4()), "message": "hello", "route": "auto"}
    response = TestClient(chat_app).post("/v1/chat", json=request)
    assert response.status_code == 200
    assert set(response.json()) == {
        "request_id", "route", "answer", "claims", "agent_name", "agent_version",
        "model_version", "index_version", "tool_calls", "safety_action", "reason",
    }


def test_chat_maps_context_too_large_to_the_typed_422_envelope() -> None:
    class OverBudgetPort:
        async def chat(self, **_: object) -> object:
            raise ContextTooLargeError("context_too_large")

    original = chat_app.state.coordinator
    chat_app.state.coordinator = CommerceAgentCoordinator(agent=OverBudgetPort())
    try:
        response = TestClient(chat_app).post(
            "/v1/chat", json={"session_id": str(uuid4()), "message": "What counts as an order?"}
        )
    finally:
        chat_app.state.coordinator = original
    assert response.status_code == 422
    assert response.json()["code"] == "context_too_large"
