"""Coordinator chat FastAPI facade with typed errors and content-free metrics."""

from __future__ import annotations

import os
from collections.abc import Mapping
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from opentelemetry import trace
from opentelemetry.propagate import extract
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from ..adapters.kagent import TOOL_ERROR_CODES, KagentCoordinatorAdapter, KagentHttpTransport
from ..contracts import ApiError, ChatRequest, ChatResponse
from ..coordinator import CommerceAgentCoordinator
from ..drift import DriftPublication
from ..inference import ContextTooLargeError
from ..observability import REQUEST_ID_ATTRIBUTE, REQUEST_ID_HEADER, configure_tracing, log_request, request_scope
from ..section03_ingestion import Section03Loader
from ..telemetry import start_chat_metrics
from .chat_page import CHAT_PAGE, CONTENT_SECURITY_POLICY


SERVICE_NAME = "edai2-coordinator"
ROUTE_NAME = "/v1/chat"
_TRACER = trace.get_tracer(__name__)
configure_tracing(SERVICE_NAME)
_REQUESTS = Counter("edai2_chat_requests", "Chat requests by stable outcome.", ("service", "route", "status"))
_DURATION = Histogram("edai2_chat_request_duration_seconds", "Chat duration by stable outcome.", ("service", "route", "status"))
for _status in ("200", "422"):
    # Start at zero. Prometheus cannot count a first request that appears as 1.
    _REQUESTS.labels(service=SERVICE_NAME, route=ROUTE_NAME, status=_status)
start_chat_metrics(tuple(KagentCoordinatorAdapter.destinations), (*TOOL_ERROR_CODES, "dependency_failure", "invalid_tool_result"))

app = FastAPI(title=SERVICE_NAME, version="0.1.0")


def create_coordinator_from_environment(
    environ: Mapping[str, str] | None = None,
) -> CommerceAgentCoordinator:
    """Build the private kagent transport from release configuration."""

    settings = os.environ if environ is None else environ
    url = settings.get("EDAI2_COORDINATOR_A2A_URL")
    key = settings.get("EDAI2_COORDINATOR_A2A_KEY")
    if not url or not key:
        return CommerceAgentCoordinator(agent=KagentCoordinatorAdapter())
    # Set only during an A/B test. Without it every question goes to the promoted agent.
    experiment = settings.get("EDAI2_CHAT_EXPERIMENT") or None
    if experiment not in (None, "agent", "model"):
        raise ValueError("EDAI2_CHAT_EXPERIMENT must be agent or model")
    manifest = settings.get("EDAI2_SECTION03_MANIFEST")
    publication = DriftPublication.from_verified(Section03Loader(manifest).verify_only()) if manifest else None
    deadline = float(settings.get("EDAI2_CHAT_DEADLINE_SECONDS", "22"))
    transport = KagentHttpTransport(url, key, publication=publication, timeout_seconds=deadline)
    return CommerceAgentCoordinator(
        agent=KagentCoordinatorAdapter(
            transport=transport, readiness=transport.is_ready, deadline_seconds=deadline,
        ),
        publication=publication,
        experiment=experiment,
    )


app.state.coordinator = create_coordinator_from_environment()


def get_coordinator() -> CommerceAgentCoordinator:
    """Return the coordinator stored on the app, so a test can replace it."""

    return app.state.coordinator


def _request_id(request: Request) -> UUID:
    """Keep the caller's request ID when it is a UUID. Otherwise create one."""

    try:
        return UUID(request.headers.get(REQUEST_ID_HEADER, ""))
    except ValueError:
        return uuid4()


def _invalid(request: Request, code: str, message: str) -> JSONResponse:
    request_id = _request_id(request)
    _observe(422, perf_counter())
    log_request("chat", request_id=request_id, status=422, reason=code)
    body = ApiError(code=code, message=message, request_id=request_id).model_dump(mode="json")
    return JSONResponse(status_code=422, content=body, headers={REQUEST_ID_HEADER: str(request_id)})


def _observe(status_code: int, started: float) -> None:
    labels = {"service": SERVICE_NAME, "route": ROUTE_NAME, "status": str(status_code)}
    _REQUESTS.labels(**labels).inc()
    _DURATION.labels(**labels).observe(perf_counter() - started)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a 422 error that does not repeat the rejected input."""

    del exc
    return _invalid(request, "validation_error", "request validation failed")


@app.exception_handler(ContextTooLargeError)
async def context_too_large_handler(request: Request, exc: ContextTooLargeError) -> JSONResponse:
    """Return a 422 error when the fixed part of the prompt is over the token budget."""

    del exc
    return _invalid(request, "context_too_large", "fixed chat context exceeds token budget")


@app.post(
    ROUTE_NAME,
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    responses={422: {"model": ApiError}},
    tags=["chat"],
)
async def chat(request: ChatRequest, http_request: Request, http_response: Response) -> ChatResponse:
    """Answer one question. The reply header carries the caller's request ID, or a new one."""

    request_id = _request_id(http_request)
    http_response.headers[REQUEST_ID_HEADER] = str(request_id)
    context = extract(http_request.headers)
    with request_scope(request_id), _TRACER.start_as_current_span("facade", context=context) as span:
        span.set_attribute(REQUEST_ID_ATTRIBUTE, str(request_id))
        started = perf_counter()
        response = await get_coordinator().chat(request)
        span.set_attribute("http.status_code", 200)
        _observe(200, started)
        log_request(
            "chat", request_id=request_id, status=200, route=response.route, safety_action=response.safety_action,
            reason=response.reason, agent_task_id=response.agent_task_id,
        )
        return response


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def page() -> HTMLResponse:
    """Serve the analyst chat page. It is one file, so opening it costs one request."""

    return HTMLResponse(CHAT_PAGE, headers={"Content-Security-Policy": CONTENT_SECURITY_POLICY})


@app.get("/healthz", tags=["probes"])
async def healthz() -> dict[str, str]:
    """Report that the process is running. This does not check the agents."""

    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/readyz", tags=["probes"])
async def readyz() -> dict[str, str]:
    """Return 200 when the coordinator agent is reachable, otherwise 503."""

    if await get_coordinator().is_ready():
        return {"status": "ready", "service": SERVICE_NAME}
    return JSONResponse(status_code=503, content={"status": "not_ready", "service": SERVICE_NAME})


@app.get("/metrics", tags=["probes"])
async def metrics() -> Response:
    """Return the Prometheus metrics of this process."""

    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


__all__ = ["app", "chat", "create_coordinator_from_environment", "get_coordinator"]
