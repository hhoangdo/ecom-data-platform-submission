"""Streamable-HTTP MCP adapter for the shared drift service."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from opentelemetry import trace

from ..api.drift import app as drift_app
from ..api.drift import get_drift_service
from ..contracts import CustomerId, DriftDetectRequest, DriftDetectResponse, TimeWindow
from . import private_transport


DRIFT_TOOL_NAME = "detect_customer_order_drift"
_TRACER = trace.get_tracer(__name__)


async def detect_customer_order_drift(
    baseline_window: TimeWindow,
    candidate_window: TimeWindow,
    id: CustomerId | None = None,
    feature_name: str = "f_customer_order_frequency_7d",
) -> DriftDetectResponse:
    """Adapt the exact drift contract to the same async API-owned service."""

    request = DriftDetectRequest(id=id, baseline_window=baseline_window, candidate_window=candidate_window, feature_name=feature_name)
    with _TRACER.start_as_current_span(DRIFT_TOOL_NAME) as span:
        result = await get_drift_service().detect(request)
        span.set_attribute("mcp.result_request_id", str(result.request_id))
        return result


DRIFT_TOOL_INPUT_SCHEMA = drift_app.openapi()["components"]["schemas"]["DriftDetectRequest"]
DRIFT_TOOL_OUTPUT_SCHEMA = drift_app.openapi()["components"]["schemas"]["DriftDetectResponse"]
def create_mcp() -> FastMCP:
    server = FastMCP("edai2-drift-mcp", stateless_http=True, json_response=True,
                     transport_security=private_transport("drift-agent"))
    server.add_tool(detect_customer_order_drift, name=DRIFT_TOOL_NAME)
    tool = server._tool_manager._tools[DRIFT_TOOL_NAME]
    tool.parameters = DriftDetectRequest.model_json_schema()
    tool.fn_metadata.output_schema = DriftDetectResponse.model_json_schema(mode="serialization")
    return server


mcp = create_mcp()
streamable_http_app = mcp.streamable_http_app()


__all__ = ["DRIFT_TOOL_INPUT_SCHEMA", "DRIFT_TOOL_NAME", "DRIFT_TOOL_OUTPUT_SCHEMA", "detect_customer_order_drift", "mcp", "streamable_http_app"]
