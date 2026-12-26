"""Offline checks for the L06 local agent runtime files and the model check."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import httpx
import pytest
import yaml

from vina_bim_shop.llm.adapters.kagent import SPECIALISTS

ROOT = Path(__file__).resolve().parents[3]


def load(path: str):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def documents(text: str) -> list[dict]:
    return [item for item in yaml.safe_load_all(text) if item]


check = load("scripts/llm/check_model_runtime.py")


def test_coordinator_sends_its_key_on_the_path_the_gateway_allows() -> None:
    rendered = subprocess.run(
        ["helm", "template", "coordinator", "infra/helm/edai2/service-agent",
         "-f", "infra/helm/edai2/values/coordinator-agent.yaml", "--set", "substrate.bucketName=local",
         "--set", "image.repository=unused", "--set", "image.tag=unused",
         "--show-only", "templates/sandboxagent.yaml"],
        cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout
    routes = documents((ROOT / "infra/agentgateway/edai2/a2a-routes.yaml").read_text(encoding="utf-8"))
    route = next(item for item in routes if item["metadata"]["name"] == "coordinator-specialist-route")
    paths = {match["path"]["value"] for rule in route["spec"]["rules"] for match in rule["matches"]}
    agents = documents(rendered)
    assert len(agents) == 3
    for agent in agents:
        for tool in agent["spec"]["declarative"]["tools"]:
            assert f"/api/a2a-sandboxes/edai2/{tool['agent']['name']}" in paths
            assert tool["headersFrom"] == [{"name": "Authorization", "valueFrom": {
                "type": "Secret", "name": "kagent-gateway-keys", "key": "coordinator-to-specialist"}}]


def test_facade_and_specialist_routes_never_share_a_path() -> None:
    routes = documents((ROOT / "infra/agentgateway/edai2/a2a-routes.yaml").read_text(encoding="utf-8"))
    paths = [match["path"]["value"] for route in routes if route["kind"] == "HTTPRoute"
             for rule in route["spec"]["rules"] for match in rule["matches"]]
    assert len(paths) == len(set(paths)) == 5


def call(name: str, arguments: object) -> dict:
    return {"name": name, "arguments": arguments}


HANDOVER = "Compare 2026-04-04 to 2026-04-11 with 2026-04-11 to 2026-05-01"


@pytest.mark.parametrize(("agent", "calls", "problem"), [
    ("support", [call("search_ecommerce_knowledge", {"query": "order frequency"})], None),
    ("support", [call("search_ecommerce_knowledge", {"query": " "})], "query is empty"),
    ("support", [call("search_ecommerce_knowledge", {"query": "x", "category": "returns"})], "invented filters"),
    ("support", [], "expected one specialist tool call"),
    ("drift", [call("detect_customer_order_drift", check.APRIL)], None),
    ("drift", [call("detect_customer_order_drift", check.MID_APRIL)], "changed ['candidate_window']"),
    ("drift", [call("detect_customer_order_drift", "not json")], "not a JSON object"),
    ("coordinator-v1-primary", [call("edai2__NS__support", {"request": "x"}),
                                call("edai2__NS__drift", {"request": HANDOVER})], None),
    ("coordinator-v1-primary", [call("edai2__NS__support", {"request": "x"}),
                                call("edai2__NS__drift", {"request": "Check drift"})], "lost dates"),
    ("coordinator-v1-primary", [call("edai2__NS__support", {"request": "x"})], "expected each specialist once"),
])
def test_check_calls_accepts_only_the_right_tools_and_arguments(agent, calls, problem) -> None:
    result = check.check_calls(agent, calls, check.APRIL)
    assert result is None if problem is None else problem in result


def test_run_case_joins_a_streamed_tool_call_and_stops_after_the_answer() -> None:
    replies = [
        [{"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "a", "function": {
            "name": "search_ecommerce_knowledge", "arguments": '{"query": '}}]}}]},
         {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"orders"}'}}]}}]},
         {"choices": [], "usage": {"prompt_tokens": 300, "completion_tokens": 20}}],
        [{"choices": [{"delta": {"content": "The tool returned a result."}}]},
         {"choices": [], "usage": {"prompt_tokens": 340, "completion_tokens": 7}}],
    ]
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        lines = [f"data: {json.dumps(chunk)}\n\n" for chunk in replies[len(sent) - 1]]
        return httpx.Response(200, text="".join(lines) + "data: [DONE]\n\n")

    with httpx.Client(base_url="http://model", transport=httpx.MockTransport(handler)) as client:
        result = check.run_case(client, "m", check.CASES[0], {"support": ("Use the tool.", "")}, 512)
    assert result["passed"] and result["calls"] == [call("search_ecommerce_knowledge", {"query": "orders"})]
    assert [turn["prompt_tokens"] for turn in result["turns"]] == [300, 340]
    assert sent[1]["messages"][-1]["role"] == "tool" and sent[1]["messages"][-1]["tool_call_id"] == "a"


def test_cache_counters_report_a_missing_metric_as_none() -> None:
    text = 'vllm:prefix_cache_hits_total{model_name="m"} 0.0\n'
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=text))
    with httpx.Client(base_url="http://model", transport=transport) as client:
        assert check.cache_counters(client) == {
            "vllm:prefix_cache_queries_total": None, "vllm:prefix_cache_hits_total": 0.0}


def test_each_agent_has_its_own_worker_pool() -> None:
    items = documents((ROOT / "infra/kagent/edai2/worker-pools.yaml").read_text(encoding="utf-8"))
    pools = {(item["metadata"]["namespace"], item["metadata"]["name"]) for item in items if item["kind"] == "WorkerPool"}
    assert pools == {("edai2", f"edai2-{name}") for name in ("coordinator", "retrieval", "drift")}


def test_agents_are_not_offered_the_search_filters() -> None:
    schema = check.tools_for("support", {})[0]["function"]["parameters"]
    assert list(schema["properties"]) == ["query"] and "$defs" not in schema


def test_each_question_gets_its_own_specialist_session_through_the_gateway() -> None:
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/kagent.yaml").read_text(encoding="utf-8"))
    # Agents call the address on the agent card, so any other value skips the gateway.
    assert values["controller"]["a2aBaseUrl"] == values["proxy"]["url"]

    policies = documents((ROOT / "infra/agentgateway/edai2/policies.yaml").read_text(encoding="utf-8"))
    policy = next(item for item in policies if item["metadata"]["name"] == "auth-coordinator-specialist")
    body = policy["spec"]["traffic"]["transformation"]["request"]["body"]
    assert "json(request.body).params.message.contextId" in body
    assert "request.headers['x-kagent-parent-context-id']" in body
    assert all(f"'-{agent}'" in body for agent in SPECIALISTS)


@pytest.mark.asyncio
async def test_short_tool_reply_gets_its_index_back_and_keeps_every_other_field(monkeypatch) -> None:
    from scripts.llm.operational_evaluation import INDEX, reference_matches
    from vina_bim_shop.llm.adapters.kagent import _tool_result
    from vina_bim_shop.llm.contracts import SearchResponse
    from vina_bim_shop.llm.mcp import retrieval

    full = SearchResponse.model_validate({
        "request_id": "00000000-0000-4000-8000-000000000001", "index_version": INDEX,
        "embedding_model": "BAAI/bge-small-en-v1.5", "matches": list(reference_matches().values()),
        "retrieval_ms": 1.0, "abstained": False, "reason": None,
    })

    class Service:
        async def search(self, request):
            assert request.top_k == 3
            return full

    monkeypatch.setattr(retrieval, "get_retrieval_service", Service)
    reply = (await retrieval.search_ecommerce_knowledge("What counts?")).model_dump(mode="json")
    assert reply["index_version"] == INDEX
    assert json.dumps(reply).count(INDEX) == 1
    call, restored = _tool_result({"name": "search_ecommerce_knowledge", "id": "call-1", "response": {"output": reply}})
    assert call.status == "succeeded" and restored == full


def test_chat_deadline_comes_from_the_environment_and_stays_22_seconds_by_default() -> None:
    from vina_bim_shop.llm.api.chat import create_coordinator_from_environment

    settings = {"EDAI2_COORDINATOR_A2A_URL": "http://gateway/a2a", "EDAI2_COORDINATOR_A2A_KEY": "key"}
    for extra, expected in (({}, 22.0), ({"EDAI2_CHAT_DEADLINE_SECONDS": "300"}, 300.0)):
        port = create_coordinator_from_environment({**settings, **extra})._agent
        assert port.deadline_seconds == expected
        assert port._transport._timeout_seconds == expected


def test_agents_must_state_the_customer_id_when_they_check_drift() -> None:
    """The live drift agent left out an optional ID, so the analyst silently lost the customer's snapshot."""

    schema = check.tools_for("drift", {})[0]["function"]["parameters"]
    assert "id" in schema["required"] and "copied exactly" in schema["properties"]["id"]["description"]
    wanted = {**check.APRIL, "id": "CUS-1"}
    lost = {key: value for key, value in wanted.items() if key != "id"}
    assert check.check_calls("drift", [{"name": "detect_customer_order_drift", "arguments": wanted}], wanted) is None
    assert "id" in check.check_calls("drift", [{"name": "detect_customer_order_drift", "arguments": lost}], wanted)
