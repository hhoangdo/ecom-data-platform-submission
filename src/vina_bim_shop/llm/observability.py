"""Content-free tracing, request IDs and request logs for the compact EDAI2 runtime."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.propagate import inject
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


_CONFIGURED = False
REQUEST_ID_HEADER = "X-Request-ID"
REQUEST_ID_ATTRIBUTE = "edai2.request_id"
_TRACE_STATE_KEY = "edai2"
_REQUEST_ID: ContextVar[UUID | None] = ContextVar("edai2_request_id", default=None)


@contextmanager
def request_scope(request_id: UUID) -> Iterator[None]:
    """Make one request ID available to everything that handles the request."""

    token = _REQUEST_ID.set(request_id)
    try:
        yield
    finally:
        _REQUEST_ID.reset(token)


def current_request_id() -> UUID | None:
    """Return the ID of the request being handled, or None outside a request."""

    return _REQUEST_ID.get()


def inject_request(headers: dict[str, str], request_id: UUID) -> None:
    """Add the request ID and the W3C trace headers to an outgoing call.

    kagent forwards only the trace headers between agents, so tracestate also carries the ID.
    """

    headers[REQUEST_ID_HEADER] = str(request_id)
    inject(headers)
    if "traceparent" in headers:
        state = trace.get_current_span().get_span_context().trace_state
        headers["tracestate"] = state.update(_TRACE_STATE_KEY, str(request_id)).to_header()


def traced_request_id(context: Context | None) -> str | None:
    """Read the request ID that arrived in tracestate."""

    try:
        return str(UUID(trace.get_current_span(context).get_span_context().trace_state.get(_TRACE_STATE_KEY)))
    except (AttributeError, TypeError, ValueError):
        return None


def log_request(event: str, **fields: object) -> None:
    """Write one JSON line. Pass IDs and outcomes only, never questions or answers."""

    context = trace.get_current_span().get_span_context()
    trace_id = f"{context.trace_id:032x}" if context.is_valid else None
    print(json.dumps({"event": event, "trace_id": trace_id, **fields}, default=str), flush=True)


def configure_tracing(
    service_name: str,
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Export spans to the configured OTLP/HTTP endpoint once per process.

    No endpoint means no provider is installed, which keeps unit tests and
    local runs free of network side effects.
    """

    global _CONFIGURED
    settings = os.environ if environ is None else environ
    endpoint = settings.get("EDAI2_OTEL_ENDPOINT")
    if not endpoint or _CONFIGURED:
        return False
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    _CONFIGURED = True
    return True


__all__ = [
    "REQUEST_ID_ATTRIBUTE", "REQUEST_ID_HEADER", "configure_tracing", "current_request_id",
    "inject_request", "log_request", "request_scope", "traced_request_id",
]
