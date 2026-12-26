"""Streamable-HTTP MCP adapter for the shared retrieval service."""

from __future__ import annotations

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from opentelemetry import trace
from pydantic import Field, StrictInt, StrictStr

from ..api.retrieval import app as retrieval_app
from ..api.retrieval import get_retrieval_service
from ..contracts import KnowledgeCategory, SearchRequest, SearchResponse, UtcDateTime
from . import private_transport, tool_span


RETRIEVAL_TOOL_NAME = "search_ecommerce_knowledge"
_TRACER = trace.get_tracer(__name__)


async def search_ecommerce_knowledge(
    query: Annotated[StrictStr, Field(min_length=1, max_length=2000)],
    top_k: Annotated[StrictInt, Field(ge=1, le=8)] = 3,
    category: KnowledgeCategory | None = None,
    effective_at: UtcDateTime | None = None,
) -> SearchResponse:
    """Search the approved Vina Bim Shop documents: metric definitions, policies and runbooks."""

    with tool_span(_TRACER, RETRIEVAL_TOOL_NAME) as span:
        request = SearchRequest(query=query, top_k=top_k, category=category, effective_at=effective_at)
        result = await get_retrieval_service().search(request)
        span.set_attribute("mcp.result_request_id", str(result.request_id))
        # The index ID is the same for every match, so the model reads it once, at the top of the reply.
        return result.model_copy(update={"matches": [
            match.model_copy(update={"citation": match.citation.model_copy(update={"index_version": None})})
            for match in result.matches
        ]})


RETRIEVAL_TOOL_INPUT_SCHEMA = retrieval_app.openapi()["components"]["schemas"]["SearchRequest"]
RETRIEVAL_TOOL_OUTPUT_SCHEMA = retrieval_app.openapi()["components"]["schemas"]["SearchResponse"]
def create_mcp() -> FastMCP:
    """Build the search tool server. Its schema shows agents only the query, not the optional filters."""

    server = FastMCP("edai2-retrieval-mcp", stateless_http=True, json_response=True,
                     transport_security=private_transport("retrieval-agent"))
    server.add_tool(search_ecommerce_knowledge, name=RETRIEVAL_TOOL_NAME)
    tool = server._tool_manager._tools[RETRIEVAL_TOOL_NAME]
    # Agents see only the query. Small models guess a category, which hides the right document,
    # and extra passages only slow the answer. The tool still accepts all three from other callers.
    tool.parameters = SearchRequest.model_json_schema()
    del tool.parameters["$defs"]
    for name in ("top_k", "category", "effective_at"):
        del tool.parameters["properties"][name]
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
