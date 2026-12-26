from __future__ import annotations

import inspect
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vina_bim_shop.llm.api.drift import app as drift_app
from vina_bim_shop.llm.api.retrieval import app as retrieval_app
from vina_bim_shop.llm.mcp.drift import (
    DRIFT_TOOL_INPUT_SCHEMA,
    DRIFT_TOOL_NAME,
    DRIFT_TOOL_OUTPUT_SCHEMA,
    detect_customer_order_drift,
)
from vina_bim_shop.llm.mcp.retrieval import (
    RETRIEVAL_TOOL_INPUT_SCHEMA,
    RETRIEVAL_TOOL_NAME,
    RETRIEVAL_TOOL_OUTPUT_SCHEMA,
    search_ecommerce_knowledge,
)
from vina_bim_shop.llm.retrieval import FeastRetrievalService, IndexUnavailableError
from vina_bim_shop.llm.drift import DriftDetectionService, FeatureUnavailableError


@pytest.mark.asyncio
@pytest.mark.parametrize(("url_key", "tool", "arguments"), [
    ("EDAI2_RETRIEVAL_MCP_URL", RETRIEVAL_TOOL_NAME, {
        "query": "What counts as customer order frequency, and which runbook should I use?",
    }),
    ("EDAI2_DRIFT_MCP_URL", DRIFT_TOOL_NAME, {
        "id": "CUS-BDG-00000004",
        "baseline_window": {"start": "2026-04-04T00:00:00Z", "end": "2026-04-11T00:00:00Z"},
        "candidate_window": {"start": "2026-04-11T00:00:00Z", "end": "2026-05-01T00:00:00Z"},
    }),
])
async def test_live_mcp_contract(url_key, tool, arguments):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    url = os.getenv(url_key)
    directory = os.getenv("EDAI2_L04_EVIDENCE_DIR")
    if not url or not directory:
        pytest.skip("Set the authorized L04 live MCP endpoint and evidence directory.")
    target = Path(directory)
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            listing = await session.list_tools()
            result = await session.call_tool(tool, arguments)
            rejected = await session.call_tool(tool, {**arguments, "id" if tool == DRIFT_TOOL_NAME else "top_k": []})
    for name, payload in (("initialize", initialized), ("list", listing), ("result", result), ("rejected", rejected)):
        (target / f"{tool}.{name}.json").write_text(payload.model_dump_json(indent=2), encoding="utf-8")
    assert set(item.name for item in listing.tools) == {tool}
    assert "#/components/" not in listing.model_dump_json()
    assert not result.isError and result.structuredContent
    assert rejected.isError
    if tool == DRIFT_TOOL_NAME:
        assert result.structuredContent["population_size"] == 11_966
        assert result.structuredContent["customer_context"]["f_customer_total_orders_90d"] == 2
    else:
        assert {"customer-order-frequency", "customer-order-frequency-runbook"} <= {
            match["citation"]["document_id"] for match in result.structuredContent["matches"]
        }


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


@pytest.mark.parametrize(("app", "name", "arguments"), [
    (retrieval_app, RETRIEVAL_TOOL_NAME, {"query": "definition"}),
    (drift_app, DRIFT_TOOL_NAME, {
        "baseline_window": {"start": "2026-04-04T00:00:00Z", "end": "2026-04-11T00:00:00Z"},
        "candidate_window": {"start": "2026-04-11T00:00:00Z", "end": "2026-04-12T00:00:00Z"},
    }),
])
def test_streamable_http_mount_initializes_and_exposes_resolvable_schema(app, name, arguments):
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        def rpc(method, params):
            reply = client.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
            })
            assert reply.status_code == 200, reply.text
            return reply.json()["result"]

        initialized = rpc("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "l04-contract-test", "version": "1"},
        })
        assert initialized["capabilities"]["tools"] is not None
        listed = rpc("tools/list", {})["tools"]
        assert [item["name"] for item in listed] == [name]
        for item in listed:
            assert "#/components/" not in json.dumps(item)
        result = rpc("tools/call", {"name": name, "arguments": arguments})
        assert result["isError"]
        expected = "index_unavailable" if name == RETRIEVAL_TOOL_NAME else "feature_unavailable"
        assert expected in result["content"][0]["text"]


def test_only_the_two_named_mcp_tools_are_declared() -> None:
    assert RETRIEVAL_TOOL_NAME == "search_ecommerce_knowledge"
    assert DRIFT_TOOL_NAME == "detect_customer_order_drift"
    assert list(inspect.signature(search_ecommerce_knowledge).parameters) == [
        "query",
        "top_k",
        "category",
        "effective_at",
    ]
    assert list(inspect.signature(detect_customer_order_drift).parameters) == [
        "baseline_window",
        "candidate_window",
        "id",
        "feature_name",
    ]
    # Three passages cover every evaluation case. The model reads each one, so more would only slow the answer.
    assert inspect.signature(search_ecommerce_knowledge).parameters["top_k"].default == 3
    assert (
        inspect.signature(detect_customer_order_drift)
        .parameters["feature_name"]
        .default
        == "f_customer_order_frequency_7d"
    )


def test_mcp_input_and_output_schemas_byte_match_openapi_components() -> None:
    retrieval_components = retrieval_app.openapi()["components"]["schemas"]
    drift_components = drift_app.openapi()["components"]["schemas"]
    assert _canonical(RETRIEVAL_TOOL_INPUT_SCHEMA) == _canonical(
        retrieval_components["SearchRequest"]
    )
    assert _canonical(RETRIEVAL_TOOL_OUTPUT_SCHEMA) == _canonical(
        retrieval_components["SearchResponse"]
    )
    assert _canonical(DRIFT_TOOL_INPUT_SCHEMA) == _canonical(
        drift_components["DriftDetectRequest"]
    )
    assert _canonical(DRIFT_TOOL_OUTPUT_SCHEMA) == _canonical(
        drift_components["DriftDetectResponse"]
    )


def test_retrieval_mcp_registers_only_its_named_tool() -> None:
    from vina_bim_shop.llm.mcp.retrieval import mcp

    assert set(mcp._tool_manager._tools) == {RETRIEVAL_TOOL_NAME}


@pytest.mark.asyncio
async def test_retrieval_mcp_uses_the_same_unavailable_service_boundary() -> None:
    original_service = retrieval_app.state.retrieval_service
    try:
        retrieval_app.state.retrieval_service = FeastRetrievalService()
        with pytest.raises(IndexUnavailableError, match="index_unavailable"):
            await search_ecommerce_knowledge(query="returns")
    finally:
        retrieval_app.state.retrieval_service = original_service


@pytest.mark.asyncio
async def test_drift_mcp_uses_the_same_unavailable_service_boundary() -> None:
    original_service = getattr(drift_app.state, "drift_service", None)
    try:
        drift_app.state.drift_service = DriftDetectionService()
        with pytest.raises(FeatureUnavailableError, match="feature_unavailable"):
            await detect_customer_order_drift(
                id=None,
                baseline_window={"start": "2026-04-04T00:00:00Z", "end": "2026-04-11T00:00:00Z"},
                candidate_window={"start": "2026-04-11T00:00:00Z", "end": "2026-04-12T00:00:00Z"},
            )
    finally:
        drift_app.state.drift_service = original_service
