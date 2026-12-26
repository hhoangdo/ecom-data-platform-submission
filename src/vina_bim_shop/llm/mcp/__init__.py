"""The two allowlisted streamable-HTTP MCP contract servers."""

from collections.abc import Iterator
from contextlib import contextmanager

from mcp.server.lowlevel.server import request_ctx
from mcp.server.transport_security import TransportSecuritySettings
from opentelemetry.propagate import extract
from opentelemetry.trace import Span, Tracer

from ..observability import REQUEST_ID_ATTRIBUTE, log_request, traced_request_id
from ..telemetry import MCP_CALLS


@contextmanager
def tool_span(tracer: Tracer, tool: str) -> Iterator[Span]:
    """Join the calling agent's trace, then log and count one tool call."""

    request = getattr(request_ctx.get(None), "request", None)
    context = extract(request.headers) if request is not None else None
    request_id, status = traced_request_id(context), "failed"
    with tracer.start_as_current_span(tool, context=context) as span:
        if request_id:
            span.set_attribute(REQUEST_ID_ATTRIBUTE, request_id)
        try:
            yield span
            status = "succeeded"
        finally:
            MCP_CALLS.labels(tool=tool, status=status).inc()
            log_request("mcp_tool", request_id=request_id, tool=tool, status=status)


def private_transport(service: str) -> TransportSecuritySettings:
    """Accept only requests addressed to localhost, this service or the private gateway."""

    hosts = ["127.0.0.1", "localhost", "[::1]", service,
             f"{service}.edai2.svc.cluster.local", "edai2-private-gateway.edai2.svc.cluster.local"]
    return TransportSecuritySettings(allowed_hosts=[value for host in hosts for value in (host, f"{host}:*")])
