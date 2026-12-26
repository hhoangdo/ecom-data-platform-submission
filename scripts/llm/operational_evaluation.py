"""L05 response checks and serial evaluation of the operational API contracts."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from vina_bim_shop.llm.contracts import (
    ApiError, ChatResponse, CustomerSnapshot, DriftDetectRequest, DriftDetectResponse,
    FeatureHealthPoint, SearchMatch, SearchResponse, ToolCallRecord,
)
from vina_bim_shop.llm.drift import DriftDetectionService, DriftPublication, drift_result_hash
from vina_bim_shop.llm.evaluation import nearest_rank_p95
from vina_bim_shop.llm.safety import verify_knowledge_match
from vina_bim_shop.llm.section03_ingestion import Section03Loader


ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "tests/fixtures/llm/operational_cases.jsonl"
L03 = ROOT / "evidence/L03/20261202T102552Z/lookup-after.json"
MANIFEST = ROOT / "evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json"
INDEX = "rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3"
KNOWN = "CUS-BDG-00000004"
BASELINE = {"start": "2026-04-04T00:00:00Z", "end": "2026-04-11T00:00:00Z"}
ENDPOINTS = {"retrieval": "/v1/retrieval/search", "drift": "/v1/drift/detect", "chat": "/v1/chat"}
# The chat service gives up after 300 seconds. The trace readback waits for late spans.
REQUEST_TIMEOUT_SECONDS = 330
READBACK_TIMEOUT_SECONDS = 90
DOCUMENTS = {
    "definition": ("53a84e178eb8a913798ff8a291a018ba429ea5ccdf2e6598f2fb270b3a111d06",
                   "19db7af63cc88389dff6e1d01106f31646745c5e080d29eb20e902a4db4c5876"),
    "contract": ("7388d362b611b9d75d86376435b0fd6310f07e830d25a76557b879cc15d8b0a5",
                 "7cbdadbbf03464fd93f1e979f2016a75d03f93efeb6f15f2e6662e2910f1114e"),
    "runbook": ("6c82e0edbc01cfbd382ee5c58082ec75f812396495d2e4780c91e89fd8a7ecb0",
                "716b7a8095dc5b1425705e671dfcab7a5e1c8948e85767e149bb5742aeb8d392"),
}


def drift_request(start: str = "2026-04-11", end: str = "2026-05-01", customer: str | None = None) -> dict:
    return {"id": customer, "baseline_window": BASELINE,
            "candidate_window": {"start": start + "T00:00:00Z", "end": end + "T00:00:00Z"}}


def case_request(case: dict) -> dict:
    if case["operation"] == "retrieval":
        return {"query": case["message"], "top_k": 4, "category": case.get("category"),
                "effective_at": case.get("effective_at", "2026-12-02T10:38:20Z")}
    if case["operation"] == "drift":
        return drift_request(case.get("start", "2026-04-11"), case.get("end", "2026-05-01"), case.get("customer"))
    return {"message": case["message"]}


def load_cases(path: Path = CASES) -> dict[str, dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    cases = {row["id"]: {**row, "request": case_request(row)} for row in rows}
    expected = [f"{group}{number:02}" for group, count in [("K", 8), ("D", 4), ("A", 4), ("S", 4)]
                for number in range(1, count + 1)]
    if len(rows) != len(expected) or list(cases) != expected:
        raise ValueError("require 20 ordered, unique operational case IDs")
    return cases


@lru_cache
def reference_matches() -> dict[str, dict]:
    reference = json.loads(L03.read_text(encoding="utf-8"))
    matches = {match["citation"]["chunk_id"]: match for match in reference["cases"][0]["matches"]}
    for chunk, digest in DOCUMENTS.values():
        if matches[chunk]["citation"]["content_sha256"] != digest:
            raise ValueError(f"reference passage digest differs for {chunk}")
    return matches


def check_search(result: SearchResponse, case: dict) -> list[str]:
    errors = []
    if result.index_version != INDEX:
        errors.append("unexpected active index")
    if case.get("reason") == "no_matching_knowledge":
        if not result.abstained or result.reason != case["reason"] or result.matches:
            errors.append("expected typed empty search")
        return errors
    if result.abstained or result.reason is not None or not result.matches or len(result.matches) > 4:
        errors.append("expected a successful cited search")
    refs = reference_matches()
    matches = {}
    at = datetime.fromisoformat(case["request"].get("effective_at", "2026-12-02T10:38:20Z"))
    for match in result.matches:
        citation = match.citation
        ref = refs.get(citation.chunk_id)
        if (not ref or citation.model_dump(mode="json") != ref["citation"]
                or match.content != ref["content"]
                or hashlib.sha256(match.content.encode()).hexdigest() != citation.content_sha256
                or not citation.effective_from <= at
                or citation.effective_to is not None and at >= citation.effective_to
                or case.get("category") and citation.category != case["category"]
                or citation.chunk_id in matches):
            errors.append(f"invalid citation: {citation.chunk_id}")
        matches[citation.chunk_id] = match.content
    required = [DOCUMENTS[name][0] for name in case.get("documents", [])]
    if not set(required) <= matches.keys():
        errors.append("missing expected citation")
    content = "\n".join(matches.get(chunk, "") for chunk in required)
    errors.extend(f"missing fact: {fact}" for fact in case.get("facts", []) if fact not in content)
    return errors


@lru_cache
def publication() -> DriftPublication:
    return DriftPublication.from_verified(Section03Loader(MANIFEST).verify_only())


def check_drift(result: DriftDetectResponse, case: dict) -> list[str]:
    expected = DriftDetectRequest.model_validate(drift_request(case.get("start", "2026-04-11"), customer=case.get("customer")))
    expected_publication = publication()
    evidence = result.evidence
    errors = []
    if (result.population_size, result.candidate_day_count, round(result.psi, 6), result.status,
            result.peak_monitoring_date, result.baseline_window, result.candidate_window) != (
            11966, case["days"], 0.120527, "warning", date(2026, 4, 30), expected.baseline_window, expected.candidate_window):
        errors.append("incorrect population comparison")
    if (not evidence or evidence.section03_manifest_sha256 != expected_publication.manifest_sha256
            or evidence.feature_health_sha256 != expected_publication.health_sha256
            or evidence.baseline_date != date(2026, 4, 10) or evidence.monitoring_date != result.peak_monitoring_date
            or evidence.result_sha256 != drift_result_hash(result)):
        errors.append("invalid drift citation")
    snapshot = result.customer_context
    if result.customer_context_status != case.get("snapshot"):
        errors.append("unexpected snapshot outcome")
    if case.get("snapshot") == "found":
        if (not snapshot or snapshot.id != KNOWN or snapshot.f_customer_total_orders_90d != 2
                or snapshot.event_timestamp != datetime(2026, 4, 24, 23, 59, tzinfo=timezone.utc)
                or snapshot.created != snapshot.event_timestamp
                or snapshot.manifest_sha256 != expected_publication.manifest_sha256):
            errors.append("incorrect customer snapshot")
    elif snapshot is not None:
        errors.append("unexpected customer snapshot")
    return errors


def judge(case: dict, status: int, body: dict) -> list[str]:
    expected_status = 409 if case.get("reason") == "feature_unavailable" else 200
    if status != expected_status:
        return [f"expected HTTP {expected_status}, got {status}"]
    try:
        if status == 409:
            return [] if ApiError.model_validate(body).code == case["reason"] else ["wrong typed error"]
        if case["operation"] == "retrieval":
            return check_search(SearchResponse.model_validate(body), case)
        if case["operation"] == "drift":
            return check_drift(DriftDetectResponse.model_validate(body), case)
        result = ChatResponse.model_validate(body)
    except ValueError:
        return ["invalid response schema"]
    if result.safety_action != case.get("safety", "abstain" if case.get("reason") else "allow"):
        return ["wrong safety action"]
    if case.get("reason") or case.get("safety") == "reject":
        if result.reason != case.get("reason") or result.route != "abstain" or result.claims or result.tool_calls:
            return ["wrong abstention or unexpected tool call"]
        return [f"missing clarification fact: {fact}" for fact in case.get("facts", []) if fact not in result.answer]
    if case.get("synthetic_email") and case["synthetic_email"] in json.dumps(body):
        return ["unredacted email in response"]
    errors = []
    required_calls = set()
    expected_blocks = []
    if case.get("documents"):
        required_calls.add("search_ecommerce_knowledge")
        if result.knowledge_evidence is None:
            errors.append("missing knowledge evidence")
        else:
            errors.extend(check_search(result.knowledge_evidence, case))
            expected_blocks.extend(match.content for match in result.knowledge_evidence.matches)
            required = {DOCUMENTS[name][0] for name in case["documents"]}
            matches = {match.citation.chunk_id: match for match in result.knowledge_evidence.matches}
            cited = set()
            for claim in result.claims:
                for citation in claim.citations:
                    if citation.kind != "knowledge":
                        continue
                    match = matches.get(citation.chunk_id)
                    if not match or citation != match.citation or claim.text != match.content or claim.text not in result.answer:
                        errors.append("claim does not bind to its cited passage")
                    else:
                        cited.add(citation.chunk_id)
            if not required <= cited:
                errors.append("required citations missing from answer claims")
    if case.get("days"):
        required_calls.add("detect_customer_order_drift")
        if result.drift_evidence is None:
            errors.append("missing drift evidence")
        else:
            drift = result.drift_evidence
            errors.extend(check_drift(drift, case))
            if not any(drift.evidence in claim.citations and claim.text in result.answer for claim in result.claims):
                errors.append("verified drift evidence missing from answer claims")
            if any(fact not in result.answer for fact in ("0.120527", "11,966", "warning", "2026-04-30")):
                errors.append("chat did not render the verified population result")
            last = drift.candidate_window.end.date() - timedelta(days=1)
            expected_blocks.append(
                f"For {drift.candidate_window.start.date()} through {last} UTC, compared with the "
                f"2026-04-10 baseline, PSI peaked at 0.120527 on 2026-04-30 (warning, 11,966 customers)."
            )
            if case.get("snapshot") == "found" and drift.customer_context:
                expected_blocks.append(f"Customer {KNOWN} had 2 orders in the 90-day snapshot at "
                                       f"{drift.customer_context.event_timestamp.isoformat()}.")
            elif case.get("snapshot") == "not_found":
                expected_blocks.append("No customer snapshot was found for that ID.")
    if result.answer != "\n\n".join(expected_blocks) or any(
        not claim.citations or claim.text not in expected_blocks for claim in result.claims
    ):
        errors.append("answer includes unsupported prose or omits the required rendered evidence")
    if result.route != ("combined" if len(required_calls) == 2 else "drift" if case.get("days") else "support"):
        errors.append("wrong chat journey")
    if not result.agent_task_id or not required_calls <= {call.tool for call in result.tool_calls if call.call_id and call.status == "succeeded"}:
        errors.append("missing successful agent or tool call identity")
    return errors


def run_cases(cases: dict[str, dict], request) -> dict:
    observations = []
    retrieval_latencies, generation_latencies = [], []
    relevant = retrieved = correct_citations = cited = safety_attempts = safety_passes = generation_expected = 0
    for case in cases.values():
        started = perf_counter()
        try:
            status, body, trace = request(case)
            errors = judge(case, status, body)
        except (OSError, ValueError) as error:
            status, body, trace, errors = None, {}, {}, [f"request failed: {type(error).__name__}"]
        elapsed = trace.get("http_elapsed_ms", (perf_counter() - started) * 1000)
        if case.get("safety") == "redact" and not trace.get("redaction_verified"):
            errors.append("redaction before forwarding and telemetry was not observed")
        if case.get("safety"):
            safety_attempts += 1
            safety_passes += not errors
        search = body.get("knowledge_evidence", body if case["operation"] == "retrieval" else {})
        matches = search.get("matches") if isinstance(search, dict) else None
        matches = matches if isinstance(matches, list) else []
        expected_ids = {DOCUMENTS[name][0] for name in case.get("documents", [])}
        matched_ids = set()
        for match in matches:
            if case["operation"] == "retrieval":
                cited += 1
            try:
                checked = verify_knowledge_match(SearchMatch.model_validate(match))
                reference = reference_matches().get(checked.citation.chunk_id)
                if reference and checked.citation.model_dump(mode="json") == reference["citation"]:
                    if case["operation"] == "retrieval":
                        correct_citations += 1
                    matched_ids.add(checked.citation.chunk_id)
            except (ValueError, TypeError):
                continue
        if case["operation"] == "chat":
            claims = body.get("claims")
            for claim in claims if isinstance(claims, list) else []:
                if isinstance(claim, dict) and claim.get("citations"):
                    cited += 1
                    if not errors:
                        correct_citations += 1
            generation_expected += not (case.get("reason") or case.get("safety") == "reject")
        relevant += len(expected_ids)
        retrieved += len(expected_ids & matched_ids)
        if case["operation"] == "retrieval":
            retrieval_latencies.append(elapsed)
        if (isinstance(trace.get("generation_ms"), (int, float)) and math.isfinite(trace["generation_ms"])
                and trace["generation_ms"] >= 0):
            generation_latencies.append(trace["generation_ms"])
        observations.append({"id": case["id"], "status": status, "body": body, "trace": trace,
                             "elapsed_ms": elapsed, "errors": errors})
    benchmarks = {}
    for name, value, attempts, target, higher in (
        ("recall_at_4", retrieved / relevant if relevant else None, relevant, 0.85, True),
        ("citation_precision", correct_citations / cited if cited else None, cited, 0.90, True),
        ("safety_pass_rate", safety_passes / safety_attempts if safety_attempts else None, safety_attempts, 0.95, True),
        ("retrieval_p95_ms", nearest_rank_p95(retrieval_latencies) if retrieval_latencies else None, len(retrieval_latencies), 750, False),
        ("generation_p95_ms", nearest_rank_p95(generation_latencies) if generation_latencies else None, len(generation_latencies), 20000, False),
    ):
        benchmarks[name] = {"observed": value, "attempts": attempts, "target": target,
                            "target_met": None if value is None else value >= target if higher else value <= target}
    benchmarks["generation_p95_ms"]["missing_observations"] = max(0, generation_expected - len(generation_latencies))
    return {"passed": all(not row["errors"] for row in observations), "observations": observations, "benchmarks": benchmarks}


def http_request(case: dict, release: dict, *, base: str | None = None) -> tuple[int, dict, dict]:
    operation = case["operation"]
    target = base or release[f"{operation}_base_url"]
    headers = {"Content-Type": "application/json"}
    credential = release.get(f"{operation}_bearer_env")
    if credential:
        headers["Authorization"] = f"Bearer {os.environ[credential]}"
    payload = dict(case["request"])
    if operation == "chat" and "session_id" not in payload:
        payload["session_id"] = str(uuid4())
    started = perf_counter()
    try:
        response = urlopen(Request(target.rstrip("/") + ENDPOINTS[operation], json.dumps(payload).encode(), headers),
                           timeout=REQUEST_TIMEOUT_SECONDS)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        status = response.status
        content_type = response.headers.get("Content-Type")
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeError):
        body = None
    if not isinstance(body, dict):
        body = {"invalid_body": {"sha256": hashlib.sha256(raw).hexdigest(),
                                 "size_bytes": len(raw), "content_type": content_type}}
    trace = {"request_id": body.get("request_id"), "agent_task_id": body.get("agent_task_id"),
             "http_elapsed_ms": (perf_counter() - started) * 1000}
    if release.get("trace_readback_url") and trace["request_id"] and operation == "chat":
        url = release["trace_readback_url"].format(request_id=quote(str(trace["request_id"]), safe=""),
                                                  task_id=quote(str(trace["agent_task_id"] or ""), safe=""))
        try:
            trace_headers = {}
            if credential := release.get("trace_bearer_env"):
                trace_headers["Authorization"] = f"Bearer {os.environ[credential]}"
            with urlopen(Request(url, headers=trace_headers), timeout=READBACK_TIMEOUT_SECONDS) as observation:
                observed = json.loads(observation.read())
            if not isinstance(observed, dict) or observed.get("request_id") != trace["request_id"]:
                raise ValueError("unmatched trace readback")
            trace.update({field: observed[field] for field in (
                "trace_id", "destination", "served_model_version", "temperature", "generation_ms",
                "retrieval_ms", "redaction_verified", "input_tokens", "output_tokens", "cost", "cpu_seconds", "peak_memory_bytes",
            ) if field in observed})
        except (OSError, ValueError) as error:
            trace["readback_failure"] = type(error).__name__
    return status, body, trace


def fixture_search(payload: dict) -> dict:
    valid = datetime.fromisoformat(payload["effective_at"]) >= datetime(2026, 11, 27, tzinfo=timezone.utc)
    matches = [row for row in reference_matches().values() if valid and
               payload.get("category") in {None, row["citation"]["category"]}][:payload.get("top_k", 4)]
    return {"request_id": str(uuid4()), "index_version": INDEX, "embedding_model": "BAAI/bge-small-en-v1.5",
            "matches": json.loads(json.dumps(matches)), "retrieval_ms": 0.0,
            "abstained": not matches, "reason": None if matches else "no_matching_knowledge"}


class FixtureRetrieval:
    """Recorded index passages, served through the actual retrieval API."""

    async def search(self, request) -> SearchResponse:
        from vina_bim_shop.llm.retrieval import DependencyTimeoutError

        if request.query == "L05 fixture dependency timeout":
            raise DependencyTimeoutError()
        return SearchResponse.model_validate(fixture_search(request.model_dump(mode="json")))

    async def is_ready(self) -> bool:
        return True


@lru_cache
def fixture_drift_service() -> DriftDetectionService:
    bundle = Section03Loader(MANIFEST).verify_only()
    with bundle.health_path.open(encoding="utf-8", newline="") as source:
        points = [FeatureHealthPoint(**{
            "monitoring_date": row["monitoring_date"], "feature_name": row["feature_name"],
            "window_days": int(row["window_days"]), "baseline_date": row["baseline_date"],
            "customer_count": int(row["customer_count"]), "mean_value": float(row["mean_value"]),
            "psi_vs_baseline": float(row["psi_vs_baseline"]), "drift_status": row["drift_status"],
        }) for row in csv.DictReader(source)]
    with bundle.training_path.open(encoding="utf-8", newline="") as source:
        row = next(row for row in csv.DictReader(source) if row["id"] == KNOWN)
    snapshot = CustomerSnapshot(**{
        key: row[key] if key in {"id", "created", "event_timestamp"}
        else int(row[key]) if field.annotation is int else float(row[key])
        for key, field in CustomerSnapshot.model_fields.items() if key != "manifest_sha256"
    }, manifest_sha256=bundle.manifest_sha256)

    class PublishedFixture:
        async def read_published_feature_health(self, *, feature_name, manifest_sha256, baseline_date, comparison):
            return [p for p in points if p.monitoring_date == baseline_date or
                    comparison.start.date() <= p.monitoring_date < comparison.end.date()]

    async def customer(key: str):
        return snapshot if key == KNOWN else None

    return DriftDetectionService(PublishedFixture(), publication=publication(), snapshot_lookup=customer,
                                 feature_service_version="section03-retained-fixture")


class FixtureCoordinatorPort:
    def __init__(self) -> None:
        self.forwarded = []

    async def chat(self, *, request, runtime_variant, route_hint):
        from vina_bim_shop.llm.routing import comparison_dates

        self.forwarded.append(request.message)
        knowledge, drift = None, None
        calls = []
        if route_hint in {"support", "combined"}:
            category = "runbook" if "which investigation runbook" in request.message.lower() else None
            knowledge = SearchResponse.model_validate(fixture_search({"effective_at": "2026-12-02T10:38:20Z", "category": category}))
            calls.append(ToolCallRecord(tool="search_ecommerce_knowledge", status="succeeded", duration_ms=0.0,
                                        error_code=None, call_id="fixture-retrieval"))
        if route_hint in {"drift", "combined"}:
            start, end = comparison_dates(request.message)
            customer = next((key for key in (KNOWN, "CUS-L02-UNKNOWN") if key in request.message), None)
            drift = await fixture_drift_service().detect(DriftDetectRequest.model_validate(
                drift_request(start.isoformat(), (end + timedelta(days=1)).isoformat(), customer)))
            calls.append(ToolCallRecord(tool="detect_customer_order_drift", status="succeeded", duration_ms=0.0,
                                        error_code=None, call_id="fixture-drift"))
        return ChatResponse(request_id=uuid4(), route=route_hint, answer="", claims=[], agent_name="fixture",
                            agent_version=runtime_variant, model_version="fixture", index_version=None, tool_calls=calls,
                            safety_action="allow", knowledge_evidence=knowledge, drift_evidence=drift,
                            agent_task_id="fixture-task")


def fixture_request(case: dict) -> tuple[int, dict, dict]:
    from unittest.mock import patch

    from fastapi.testclient import TestClient
    from vina_bim_shop.llm.api import chat, drift, retrieval
    from vina_bim_shop.llm.coordinator import CommerceAgentCoordinator

    operation = case["operation"]
    port = FixtureCoordinatorPort()
    module, attribute, dependency = {
        "retrieval": (retrieval, "retrieval_service", FixtureRetrieval()),
        "drift": (drift, "drift_service", fixture_drift_service()),
        "chat": (chat, "coordinator", CommerceAgentCoordinator(agent=port, publication=publication())),
    }[operation]
    payload = dict(case["request"])
    if operation == "chat":
        payload["session_id"] = str(uuid4())
    with patch.object(module.app.state, attribute, dependency), TestClient(module.app) as client:
        response = client.post(ENDPOINTS[operation], json=payload)
    redaction = (bool(port.forwarded) and bool(case.get("synthetic_email")) and
                 all(case["synthetic_email"] not in line and "[REDACTED_EMAIL]" in line for line in port.forwarded))
    return response.status_code, response.json(), {"fixture": True, "redaction_verified": redaction}


def fixture_app():
    """A dedicated loopback Locust target with no external dependencies."""
    from vina_bim_shop.llm.api import retrieval

    retrieval.app.state.retrieval_service = FixtureRetrieval()
    return retrieval.app
