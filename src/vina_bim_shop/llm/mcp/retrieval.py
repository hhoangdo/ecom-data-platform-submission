"""Streamable-HTTP MCP adapter for the shared retrieval service."""

from __future__ import annotations

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from opentelemetry import trace
from pydantic import Field, StrictInt, StrictStr

from ..api.retrieval import app as retrieval_app
from ..api.retrieval import get_retrieval_service
from ..contracts import KnowledgeCategory, SearchRequest, SearchResponse, UtcDateTime
from . import private_transport


RETRIEVAL_TOOL_NAME = "search_ecommerce_knowledge"
_TRACER = trace.get_tracer(__name__)


async def search_ecommerce_knowledge(
    query: Annotated[StrictStr, Field(min_length=1, max_length=2000)],
    top_k: Annotated[StrictInt, Field(ge=1, le=8)] = 4,
    category: KnowledgeCategory | None = None,
    effective_at: UtcDateTime | None = None,
) -> SearchResponse:
    """Adapt the exact search contract to the same async retrieval service."""

    request = SearchRequest(query=query, top_k=top_k, category=category, effective_at=effective_at)
    with _TRACER.start_as_current_span(RETRIEVAL_TOOL_NAME) as span:
        result = await get_retrieval_service().search(request)
        span.set_attribute("mcp.result_request_id", str(result.request_id))
        return result


RETRIEVAL_TOOL_INPUT_SCHEMA = retrieval_app.openapi()["components"]["schemas"]["SearchRequest"]
RETRIEVAL_TOOL_OUTPUT_SCHEMA = retrieval_app.openapi()["components"]["schemas"]["SearchResponse"]
def create_mcp() -> FastMCP:
    server = FastMCP("edai2-retrieval-mcp", stateless_http=True, json_response=True,
                     transport_security=private_transport("retrieval-agent"))
    server.add_tool(search_ecommerce_knowledge, name=RETRIEVAL_TOOL_NAME)
    tool = server._tool_manager._tools[RETRIEVAL_TOOL_NAME]
    tool.parameters = SearchRequest.model_json_schema()
    tool.fn_metadata.output_schema = SearchResponse.model_json_schema(mode="serialization")
    return server


mcp = create_mcp()
streamable_http_app = mcp.streamable_http_app()


__all__ = [
    "RETRIEVAL_TOOL_INPUT_SCHEMA",
    "RETRIEVAL_TOOL_NAME",
    "RETRIEVAL_TOOL_OUTPUT_SCHEMA",
    "mcp",
    "search_ecommerce_knowledge",
    "streamable_http_app",
]
