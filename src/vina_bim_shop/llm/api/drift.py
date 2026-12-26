"""FastAPI drift surface with local dependency-aware probes."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from collections.abc import Mapping
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry import trace
from opentelemetry.propagate import extract
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.routing import Mount

from ..contracts import ApiError, DriftDetectRequest, DriftDetectResponse
from ..drift import DependencyFailureError, DependencyTimeoutError, DriftDetectionService, DriftPublication, FeatureUnavailableError
from ..observability import configure_tracing
from ..section03_ingestion import Section03Loader


SERVICE_NAME = "edai2-drift-agent"
ROUTE_NAME = "/v1/drift/detect"
_TRACER = trace.get_tracer(__name__)
configure_tracing(SERVICE_NAME)
_REQUESTS = Counter("edai2_drift_requests", "Drift HTTP requests by stable outcome.", ("service", "route", "status"))
_DURATION = Histogram("edai2_drift_request_duration_seconds", "Drift HTTP request duration by stable outcome.", ("service", "route", "status"))
for _status in ("200", "409", "422", "503"):
    # Start at zero. Prometheus cannot count a first request that appears as 1.
    _REQUESTS.labels(service=SERVICE_NAME, route=ROUTE_NAME, status=_status)

@asynccontextmanager
async def lifespan(application: FastAPI):
    """Serve a new MCP server from this app while it runs, then remove its route."""

    from ..mcp.drift import create_mcp

    server = create_mcp()
    mount = Mount("/", app=server.streamable_http_app())
    application.routes.append(mount)
    try:
        async with server.session_manager.run():
            yield
    finally:
        application.routes.remove(mount)


app = FastAPI(title=SERVICE_NAME, version="0.1.0", lifespan=lifespan)


def create_drift_service_from_environment(
    environ: Mapping[str, str] | None = None,
) -> DriftDetectionService:
    """Build the real Section 03 PostgreSQL service or an unavailable dependency."""

    settings = os.environ if environ is None else environ
    dsn = settings.get("EDAI2_POSTGRES_DSN")
    manifest = settings.get("EDAI2_SECTION03_MANIFEST")
    feast_repo = settings.get("EDAI2_FEAST_REPO")
    if not (dsn and manifest and feast_repo):
        return DriftDetectionService()
    try:
        publication = DriftPublication.from_verified(Section03Loader(manifest).verify_only())
    except ValueError:
        return DriftDetectionService()
    from ..adapters.operations_rag import OperationsStore

    store = OperationsStore(dsn, feast_repo)

    async def snapshot(customer_id: str):
        """Read a customer from the online store, only if the row belongs to the published manifest."""

        return await store.lookup_customer(customer_id, publication.manifest_sha256)

    return DriftDetectionService(
        feast=store, publication=publication, snapshot_lookup=snapshot,
        feature_service_version=publication.manifest_sha256,
    )


app.state.drift_service = create_drift_service_from_environment()


def get_drift_service() -> DriftDetectionService:
    """Return the shared service used by HTTP and streamable MCP adapters."""

    return app.state.drift_service


def _error_body(code: str, message: str) -> dict[str, object]:
    return ApiError(code=code, message=message, request_id=uuid4()).model_dump(mode="json")


def _observe(status_code: int, started: float) -> None:
    labels = {"service": SERVICE_NAME, "route": ROUTE_NAME, "status": str(status_code)}
    _REQUESTS.labels(**labels).inc()
    _DURATION.labels(**labels).observe(perf_counter() - started)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Map malformed request models to the shared typed validation envelope."""

    del request, exc
    _observe(422, perf_counter())
    return JSONResponse(status_code=422, content=_error_body("validation_error", "request validation failed"))


@app.post(ROUTE_NAME, response_model=DriftDetectResponse, responses={409: {"model": ApiError}, 422: {"model": ApiError}, 503: {"model": ApiError}}, tags=["drift"])
async def detect(request: DriftDetectRequest, http_request: Request) -> DriftDetectResponse | JSONResponse:
    """Return one validated population-drift observation without fabricating data."""

    with _TRACER.start_as_current_span("retrieval/drift API", context=extract(http_request.headers)) as span:
        response = await _detect(request)
        span.set_attribute("http.status_code", response.status_code if isinstance(response, JSONResponse) else 200)
        return response


async def _detect(request: DriftDetectRequest) -> DriftDetectResponse | JSONResponse:
    started = perf_counter()
    try:
        response = await get_drift_service().detect(request)
    except FeatureUnavailableError as error:
        _observe(409, started)
        publication = get_drift_service().publication
        detail = error.detail
        if publication:
            detail += f". Published monitoring dates: {publication.monitoring_start} through {publication.monitoring_end}"
        return JSONResponse(status_code=409, content=_error_body("feature_unavailable", detail))
    except DependencyTimeoutError:
        _observe(503, started)
        return JSONResponse(status_code=503, content=_error_body("dependency_timeout", "drift dependency timed out"))
    except ValueError:
        _observe(422, started)
        return JSONResponse(status_code=422, content=_error_body("validation_error", "request validation failed"))
    except DependencyFailureError:
        _observe(503, started)
        return JSONResponse(status_code=503, content=_error_body("dependency_failure", "drift dependency is unavailable"))
    _observe(200, started)
    return response


@app.get("/healthz", tags=["probes"])
async def healthz() -> dict[str, str]:
    """Report process liveness without an external dependency call."""

    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/readyz", tags=["probes"])
async def readyz() -> JSONResponse:
    """Report ready only after the strict prerequisite hash is active."""

    try:
        ready = await get_drift_service().is_ready()
    except Exception:
        ready = False
    publication = get_drift_service().publication
    payload = {"status": "ready" if ready else "not_ready", "service": SERVICE_NAME}
    if publication:
        payload.update(publication.metadata())
    return JSONResponse(status_code=200 if ready else 503, content=payload)


@app.get("/metrics", tags=["probes"])
async def metrics() -> Response:
    """Return Prometheus text with no customer or request-content labels."""

    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


__all__ = ["app", "create_drift_service_from_environment", "detect", "get_drift_service"]
