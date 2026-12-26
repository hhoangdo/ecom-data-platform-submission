"""One request ID through the chat, A2A and MCP, and one count for each failure."""

from __future__ import annotations

import json
import subprocess
import sys
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import REGISTRY

from scripts.llm.operational_evaluation import FixtureCoordinatorPort, drift_request, fixture_drift_service, load_cases, publication
from vina_bim_shop.llm.adapters.kagent import KagentHttpTransport
from vina_bim_shop.llm.api import chat as chat_api
from vina_bim_shop.llm.api import drift as drift_api
from vina_bim_shop.llm.contracts import ChatRequest, ToolCallRecord
from vina_bim_shop.llm.coordinator import CommerceAgentCoordinator
from vina_bim_shop.llm.inference import IdempotentConnectionError
from vina_bim_shop.llm.observability import request_scope

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
PARENT = f"00-{TRACE}-00f067aa0ba902b7-01"
COMBINED = load_cases()["D04"]["message"]


@pytest.fixture
def spans(monkeypatch):
    exporter, provider = InMemorySpanExporter(), TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    from vina_bim_shop.llm.mcp import drift as drift_mcp

    for module in (chat_api, drift_api, drift_mcp):
        monkeypatch.setattr(module, "_TRACER", provider.get_tracer("test"))
    return exporter


def total(name: str, **labels) -> float:
    return sum(s.value for m in REGISTRY.collect() for s in m.samples
               if s.name == name and labels.items() <= s.labels.items())


def failures() -> float:
    return total("edai2_agent_failures_total") + total("edai2_api_tool_failures_total")


class Port:
    """Return the fixture answer after an optional change."""

    def __init__(self, change=lambda response: response) -> None:
        self.change = change

    async def chat(self, **kwargs):
        return self.change(await FixtureCoordinatorPort().chat(**kwargs))


class Broken:
    def __init__(self, error) -> None:
        self.error = error

    async def chat(self, **kwargs):
        raise self.error


def ask(monkeypatch, port, message=COMBINED, headers=None):
    monkeypatch.setattr(chat_api.app.state, "coordinator", CommerceAgentCoordinator(agent=port, publication=publication()))
    return TestClient(chat_api.app).post(
        "/v1/chat", json={"message": message, "session_id": str(uuid4())}, headers=headers or {})


def without_drift(calls):
    def change(response):
        kept = [call for call in response.tool_calls if call.tool != "detect_customer_order_drift"]
        return response.model_copy(update={"drift_evidence": None, "tool_calls": kept + calls})
    return change


def test_the_chat_page_shows_every_part_of_the_answer_without_other_downloads() -> None:
    page = TestClient(chat_api.app).get("/")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in page.headers["content-security-policy"]
    for part in ("answer", "citations", "safety", "request-id"):
        assert f'id="{part}"' in page.text
    assert "/v1/chat" in page.text
    assert "src=" not in page.text and "<link" not in page.text and "innerHTML" not in page.text


def test_the_old_evidence_page_is_gone() -> None:
    assert TestClient(chat_api.app).get("/evidence/auth-rate-limit").status_code == 404


def test_a_valid_request_id_is_kept_and_any_other_value_is_replaced(monkeypatch) -> None:
    given = str(uuid4())
    answer = ask(monkeypatch, Port(), headers={"X-Request-ID": given})
    assert answer.json()["request_id"] == answer.headers["x-request-id"] == given
    for value in (None, "<script>"):
        answer = ask(monkeypatch, Port(), headers={"X-Request-ID": value} if value else None)
        assert str(UUID(answer.headers["x-request-id"])) == answer.json()["request_id"] != given


def test_refusals_and_errors_also_carry_the_request_id(monkeypatch) -> None:
    given = str(uuid4())
    headers = {"X-Request-ID": given}
    assert ask(monkeypatch, Port(), "What's the weather tomorrow?", headers).json()["request_id"] == given
    invalid = TestClient(chat_api.app).post("/v1/chat", json={}, headers=headers)
    assert invalid.status_code == 422
    assert invalid.json()["request_id"] == invalid.headers["x-request-id"] == given


async def send(seen, request_id):
    def remote(request):
        seen.append(request)
        body = json.loads(request.content)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "id": "task", "status": {"state": "completed"}, "history": []}})

    transport = KagentHttpTransport("http://gateway/a2a", "key", http_transport=httpx.MockTransport(remote))
    with request_scope(request_id):
        return await transport("coordinator-v1-primary", ChatRequest(session_id=uuid4(), message="x"), "support")


@pytest.mark.asyncio
async def test_a_repeated_request_id_never_shares_an_agent_session(capsys) -> None:
    seen, request_id = [], uuid4()
    replies = [await send(seen, request_id) for _ in range(2)]
    contexts = [json.loads(item.content)["params"]["message"]["contextId"] for item in seen]
    assert all(context.startswith(f"{request_id}-") for context in contexts) and len(set(contexts)) == 2
    assert {reply.request_id for reply in replies} == {request_id}
    assert {item.headers["x-request-id"] for item in seen} == {str(request_id)}
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [(line["request_id"], line["agent_session"]) for line in logged] == [(str(request_id), item) for item in contexts]


@pytest.mark.asyncio
async def test_a2a_carries_the_trace_and_the_request_id(spans) -> None:
    seen, request_id = [], uuid4()
    with chat_api._TRACER.start_as_current_span("facade") as span:
        await send(seen, request_id)
        trace_id = f"{span.get_span_context().trace_id:032x}"
    assert seen[0].headers["traceparent"].split("-")[1] == trace_id
    assert f"edai2={request_id}" in seen[0].headers["tracestate"]


def test_chat_and_drift_api_join_the_callers_trace(monkeypatch, spans) -> None:
    given = str(uuid4())
    ask(monkeypatch, Port(), headers={"traceparent": PARENT, "X-Request-ID": given})
    monkeypatch.setattr(drift_api.app.state, "drift_service", fixture_drift_service())
    reply = TestClient(drift_api.app).post("/v1/drift/detect", json=drift_request(), headers={"traceparent": PARENT})
    assert reply.status_code == 200
    chat, drift = spans.get_finished_spans()
    assert {f"{span.context.trace_id:032x}" for span in (chat, drift)} == {TRACE}
    assert chat.attributes["edai2.request_id"] == given


def test_the_mcp_tool_joins_the_trace_reads_the_request_id_and_counts_its_calls(monkeypatch, spans) -> None:
    from vina_bim_shop.llm.mcp.drift import create_mcp

    given, tool = str(uuid4()), "detect_customer_order_drift"
    headers = {"traceparent": PARENT, "tracestate": f"edai2={given}", "accept": "application/json, text/event-stream"}

    def call(client, arguments):
        return client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": tool, "arguments": arguments}}).json()["result"]

    before = {status: total("edai2_mcp_calls_total", tool=tool, status=status) for status in ("succeeded", "failed")}
    monkeypatch.setattr(drift_api.app.state, "drift_service", fixture_drift_service())
    with TestClient(create_mcp().streamable_http_app(), base_url="http://localhost") as client:
        assert not call(client, drift_request()).get("isError")
        assert call(client, {**drift_request(), "feature_name": "unknown"})["isError"]
    assert len(spans.get_finished_spans()) == 2
    for span in spans.get_finished_spans():
        assert f"{span.context.trace_id:032x}" == TRACE
        assert span.attributes["edai2.request_id"] == given
    assert total("edai2_mcp_calls_total", tool=tool, status="succeeded") == before["succeeded"] + 1
    assert total("edai2_mcp_calls_total", tool=tool, status="failed") == before["failed"] + 1


def test_agents_forward_only_the_trace_headers_to_their_tool() -> None:
    from pathlib import Path

    template = (Path(__file__).resolve().parents[3] / "infra/helm/edai2/service-agent/templates/sandboxagent.yaml").read_text(encoding="utf-8")
    tools = [line for line in template.splitlines() if "kind: RemoteMCPServer" in line]
    assert len(tools) == 2 and all("allowedHeaders: [traceparent, tracestate]" in line for line in tools)


FAILED = ToolCallRecord(tool="detect_customer_order_drift", status="failed", duration_ms=None, error_code="dependency_failure")


@pytest.mark.parametrize(("port", "metric", "labels"), [
    (Port(without_drift([FAILED])), "edai2_api_tool_failures_total",
     {"tool": "detect_customer_order_drift", "error_code": "dependency_failure"}),
    # A stopped tool server leaves no tool record, because the specialist fails before the call.
    (Port(without_drift([])), "edai2_agent_failures_total", {"agent": "drift"}),
    (Port(without_drift([FAILED.model_copy(update={"status": "succeeded", "error_code": None})])),
     "edai2_api_tool_failures_total", {"tool": "detect_customer_order_drift", "error_code": "unverified_result"}),
    (Broken(TimeoutError()), "edai2_agent_failures_total", {"agent": "coordinator"}),
    (Broken(IdempotentConnectionError("down")), "edai2_agent_failures_total", {"agent": "coordinator"}),
])
def test_each_failure_is_counted_exactly_once_even_when_http_returns_200(monkeypatch, port, metric, labels) -> None:
    before, named = failures(), total(metric, **labels)
    assert ask(monkeypatch, port).status_code == 200
    assert failures() == before + 1
    assert total(metric, **labels) == named + 1


def test_a_good_answer_counts_calls_and_no_failure(monkeypatch) -> None:
    before = failures()
    agents = {name: total("edai2_agent_calls_total", agent=name) for name in ("coordinator", "support", "drift")}
    tools, allowed = total("edai2_api_tool_calls_total"), total("edai2_safety_actions_total", safety_action="allow")
    assert ask(monkeypatch, Port()).json()["safety_action"] == "allow"
    assert failures() == before
    assert {name: total("edai2_agent_calls_total", agent=name) - count for name, count in agents.items()} == {
        "coordinator": 1, "support": 1, "drift": 1}
    assert total("edai2_api_tool_calls_total") == tools + 2
    assert total("edai2_safety_actions_total", safety_action="allow") == allowed + 1


def test_a_refusal_counts_a_safety_action_and_no_agent(monkeypatch) -> None:
    calls, abstained, before = total("edai2_agent_calls_total"), total("edai2_safety_actions_total", safety_action="abstain"), failures()
    ask(monkeypatch, Port(), "What's the weather tomorrow?")
    assert (total("edai2_agent_calls_total"), failures()) == (calls, before)
    assert total("edai2_safety_actions_total", safety_action="abstain") == abstained + 1


@pytest.mark.parametrize("error", [None, TimeoutError()])
def test_active_requests_rise_during_the_call_and_always_return_to_zero(monkeypatch, error) -> None:
    during = {}

    class Watching:
        async def chat(self, **kwargs):
            during.update({name: total("edai2_agent_active_requests", agent=name) for name in ("coordinator", "support", "drift")})
            if error:
                raise error
            return await FixtureCoordinatorPort().chat(**kwargs)

    ask(monkeypatch, Watching(), load_cases()["D01"]["message"])
    assert during == {"coordinator": 1, "support": 0, "drift": 1}
    assert total("edai2_agent_active_requests") == 0


def _usage(*pairs):
    return [{"parts": [], "metadata": {"adk_usage_metadata": {"promptTokenCount": i, "candidatesTokenCount": o}}} for i, o in pairs]


@pytest.mark.asyncio
@pytest.mark.parametrize(("specialist", "recorded"), [
    (httpx.Response(200, json={"data": [{"history": _usage((10, 1), (20, 2))}]}), True),
    (httpx.Response(200, json={"data": [{"history": [{"parts": []}]}]}), False),
    (httpx.Response(503), False),
])
async def test_tokens_per_request_are_recorded_only_when_every_agent_reported_them(specialist, recorded) -> None:
    def remote(request):
        if request.method == "GET":
            return specialist
        call = {"kind": "data", "metadata": {"adk_type": "function_call"}, "data": {"name": "edai2__NS__support"}}
        return httpx.Response(200, json={"id": json.loads(request.content)["id"], "result": {
            "id": "t", "status": {"state": "completed"}, "history": [{"parts": [call]}, *_usage((100, 5))]}})

    def reading():
        return {kind: (total("edai2_chat_request_tokens_count", kind=kind), total("edai2_chat_request_tokens_sum", kind=kind))
                for kind in ("input", "output")}

    before = reading()
    transport = KagentHttpTransport("http://gateway/a2a", "key", http_transport=httpx.MockTransport(remote))
    await transport("coordinator-v1-primary", ChatRequest(session_id=uuid4(), message="x"), "support")
    expected = {"input": (1, 130), "output": (1, 8)} if recorded else {"input": (0, 0), "output": (0, 0)}
    assert {kind: tuple(new - old for new, old in zip(value, before[kind])) for kind, value in reading().items()} == expected


def test_failure_counters_exist_at_zero_before_the_first_failure() -> None:
    """Prometheus cannot see the first failure of a counter that did not exist before it."""
    text = TestClient(chat_api.app).get("/metrics").text
    assert 'edai2_agent_failures_total{agent="drift",agent_config="v1-primary"}' in text
    assert 'edai2_api_tool_failures_total{error_code="unverified_result",tool="search_ecommerce_knowledge"}' in text


def test_the_request_log_has_the_id_and_no_content(monkeypatch, capsys) -> None:
    given = str(uuid4())
    ask(monkeypatch, Port(), headers={"X-Request-ID": given})
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["request_id"] == given and line["event"] == "chat" and line["status"] == 200
    assert COMBINED not in json.dumps(line)


def test_request_counters_start_at_zero() -> None:
    """Prometheus needs the zero. A counter that appears at 1 hides the first request."""
    code = (
        "from prometheus_client import REGISTRY\n"
        "import vina_bim_shop.llm.api.chat, vina_bim_shop.llm.api.drift, vina_bim_shop.llm.api.retrieval\n"
        "print(sorted((s.name, s.labels['status'], s.value) for m in REGISTRY.collect() for s in m.samples\n"
        "      if s.name in ('edai2_chat_requests_total', 'edai2_drift_requests_total', 'edai2_retrieval_requests_total')))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert eval(done.stdout) == [
        *(("edai2_chat_requests_total", status, 0.0) for status in ("200", "422")),
        *(("edai2_drift_requests_total", status, 0.0) for status in ("200", "409", "422", "503")),
        *(("edai2_retrieval_requests_total", status, 0.0) for status in ("200", "409", "422", "503")),
    ]
