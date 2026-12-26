"""FastAPI retrieval surface with route-local readiness and error mapping."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from collections.abc import Mapping
from typing import Annotated
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Path, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from opentelemetry import trace
from opentelemetry.propagate import extract
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.routing import Mount

from ..adapters.feast_postgres import FeastPostgresAdapter
from ..contracts import ApiError, CustomerId, CustomerSnapshot, SearchMatch, SearchRequest, SearchResponse, Sha256
from ..section03_ingestion import Section03Loader
from ..indexing import PinnedBgeEmbedder
from ..observability import configure_tracing
from ..retrieval import DependencyTimeoutError, FeastRetrievalService, IndexUnavailableError
from ..safety import CitationIntegrityError


SERVICE_NAME = "edai2-retrieval-agent"
ROUTE_NAME = "/v1/retrieval/search"
_TRACER = trace.get_tracer(__name__)
configure_tracing(SERVICE_NAME)
_REQUESTS = Counter(
    "edai2_retrieval_requests",
    "Retrieval HTTP requests by stable outcome.",
    ("service", "route", "status"),
)
_DURATION = Histogram(
    "edai2_retrieval_request_duration_seconds",
    "Retrieval HTTP request duration by stable outcome.",
    ("service", "route", "status"),
)
for _status in ("200", "409", "422", "503"):
    # Start at zero. Prometheus cannot count a first request that appears as 1.
    _REQUESTS.labels(service=SERVICE_NAME, route=ROUTE_NAME, status=_status)

@asynccontextmanager
async def lifespan(application: FastAPI):
    """Run one readiness check to warm up the first search, then serve MCP from this app while it runs."""

    from ..mcp.retrieval import create_mcp

    await get_retrieval_service().is_ready()
    server = create_mcp()
    mount = Mount("/", app=server.streamable_http_app())
    application.routes.append(mount)
    try:
        async with server.session_manager.run():
            yield
    finally:
        application.routes.remove(mount)


app = FastAPI(title=SERVICE_NAME, version="0.1.0", lifespan=lifespan)


class _KindPreflightFakeRetrieval:
    """Expose a verified-empty retrieval dependency for the dedicated Kind smoke."""

    async def active_version(self) -> str:
        """Return the fixed local-only index identity."""

        return "kind-preflight-empty"

    async def candidate_complete(self, index_version: str) -> bool:
        """Accept only the fixed local-only index identity."""

        return index_version == "kind-preflight-empty"

    async def is_validated(self, index_version: str) -> bool:
        """Accept only the fixed local-only index identity."""

        return index_version == "kind-preflight-empty"

    async def search_documents(
        self,
        vector: list[float],
        *,
        top_k: int,
        category: str | None,
        effective_at: object,
    ) -> list[object]:
        """Return no documents so the API emits a typed abstention."""

        del vector, top_k, category, effective_at
        return []

    async def get_verified_chunk(
        self,
        *,
        chunk_id: str,
        content_sha256: str,
    ) -> None:
        """Return no chunk because the fake dependency never returns matches."""

        del chunk_id, content_sha256
        return None


class _KindPreflightFakeEmbedder:
    """Provide the required query adapter without generating retrieval content."""

    async def embed_query(self, query: str) -> list[float]:
        """Return a fixed-dimensional zero vector for the empty local slice."""

        del query
        return [0.0] * 384


_KIND_PREFLIGHT_ENVIRONMENT = {
    "EDAI2_ENVIRONMENT": "local",
    "EDAI2_RUNTIME_MODE": "kind-preflight",
    "EDAI2_ALLOW_FAKE_RETRIEVAL": "1",
}


def create_retrieval_service_from_environment(
    environ: Mapping[str, str] | None = None,
) -> FeastRetrievalService:
    """Build the real PostgreSQL/Feast service, the exact local Kind fake, or fail closed."""

    settings = os.environ if environ is None else environ
    if settings.get("EDAI2_RUNTIME_MODE") == "kind-preflight" or settings.get("EDAI2_ALLOW_FAKE_RETRIEVAL") == "1":
        if {name: settings.get(name) for name in _KIND_PREFLIGHT_ENVIRONMENT} != _KIND_PREFLIGHT_ENVIRONMENT:
            raise RuntimeError("kind-preflight retrieval requires the exact local environment gate")
        return FeastRetrievalService(
            feast=_KindPreflightFakeRetrieval(),
            embedder=_KindPreflightFakeEmbedder(),
        )
    dsn = settings.get("EDAI2_POSTGRES_DSN")
    model_path = settings.get("EDAI2_EMBEDDING_MODEL_PATH")
    if dsn and model_path:
        feast_repo = settings.get("EDAI2_FEAST_REPO")
        if feast_repo:
            from ..adapters.operations_rag import OperationsStore, embedding_config_sha256, verified_model

            snapshot, model_files = verified_model(settings)
            embedder = PinnedBgeEmbedder(model_path=snapshot)
            if settings.get("EDAI2_EMBEDDING_WARMUP", "1") != "0":
                embedder.warmup()
            store = OperationsStore(dsn, feast_repo, embedding_config=embedding_config_sha256(model_files))
            manifest_path = settings.get("EDAI2_SECTION03_MANIFEST")
            try:
                manifest_hash = Section03Loader(manifest_path).verify_only().manifest_sha256 if manifest_path else None
            except ValueError:
                return FeastRetrievalService()
            return FeastRetrievalService(feast=store, embedder=embedder, section03_manifest_sha256=manifest_hash)
        embedder = PinnedBgeEmbedder(model_path=model_path)
        if settings.get("EDAI2_EMBEDDING_WARMUP", "1") != "0":
            embedder.warmup()
        return FeastRetrievalService(
            feast=FeastPostgresAdapter(dsn=dsn),
            embedder=embedder,
        )
    if dsn or model_path:
        raise RuntimeError(
            "retrieval runtime requires both EDAI2_POSTGRES_DSN and EDAI2_EMBEDDING_MODEL_PATH"
        )
    return FeastRetrievalService()


app.state.retrieval_service = create_retrieval_service_from_environment()


def get_retrieval_service() -> FeastRetrievalService:
    """Return the app-owned retrieval dependency for HTTP and MCP adapters."""

    return app.state.retrieval_service


def _error_body(code: str, message: str) -> dict[str, object]:
    return ApiError(code=code, message=message, request_id=uuid4()).model_dump(mode="json")


def _observe(status_code: int, started: float) -> None:
    labels = {"service": SERVICE_NAME, "route": ROUTE_NAME, "status": str(status_code)}
    _REQUESTS.labels(**labels).inc()
    _DURATION.labels(**labels).observe(perf_counter() - started)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return a sanitized, typed envelope for invalid retrieval input."""

    del request, exc
    started = perf_counter()
    _observe(status.HTTP_422_UNPROCESSABLE_CONTENT, started)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=_error_body("validation_error", "request validation failed"),
    )


@app.get("/v1/retrieval/customers/{id}", response_model=CustomerSnapshot, tags=["retrieval"])
async def lookup_customer(id: CustomerId) -> CustomerSnapshot | JSONResponse:
    """Return one customer snapshot, 404 when the ID is unknown, or 503 when the store cannot answer."""

    try:
        result = await get_retrieval_service().lookup_customer(id)
    except TimeoutError:
        return JSONResponse(status_code=503, content=_error_body("dependency_timeout", "customer lookup timed out"))
    except (OSError, ValueError):
        return JSONResponse(status_code=503, content=_error_body("dependency_failure", "customer lookup unavailable"))
    if result is None:
        return JSONResponse(status_code=404, content=_error_body("customer_not_found", "customer snapshot was not found"))
    return result


@app.get("/v1/retrieval/chunks/{index_version}/{chunk_id}", response_model=SearchMatch, tags=["retrieval"])
async def lookup_chunk(
    index_version: Annotated[str, Path(pattern=r"^rag-[0-9a-f]{64}$")], chunk_id: Sha256,
) -> SearchMatch | JSONResponse:
    """Return one active passage: 404 if not found, 409 if unverified, 503 if the store cannot answer."""

    try:
        result = await get_retrieval_service().lookup_chunk(index_version, chunk_id)
    except IndexUnavailableError:
        return JSONResponse(status_code=409, content=_error_body("index_unavailable", "verified active index is unavailable"))
    except CitationIntegrityError:
        return JSONResponse(status_code=409, content=_error_body("citation_integrity", "stored passage could not be verified"))
    except TimeoutError:
        return JSONResponse(status_code=503, content=_error_body("dependency_timeout", "chunk lookup timed out"))
    except OSError:
        return JSONResponse(status_code=503, content=_error_body("dependency_failure", "chunk lookup unavailable"))
    if result is None:
        return JSONResponse(status_code=404, content=_error_body("chunk_not_found", "active chunk was not found"))
    return result


@app.post(
    ROUTE_NAME,
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    responses={
        409: {"model": ApiError},
        422: {"model": ApiError},
        503: {"model": ApiError},
    },
    tags=["retrieval"],
)
async def search(request: SearchRequest, http_request: Request) -> SearchResponse | JSONResponse:
    """Run one validated retrieval request without fabricating data."""

    context = extract(http_request.headers)
    with _TRACER.start_as_current_span("retrieval/drift API", context=context) as span:
        started = perf_counter()
        try:
            response = await get_retrieval_service().search(request)
        except CitationIntegrityError:
            _observe(status.HTTP_409_CONFLICT, started)
            span.set_attribute("http.status_code", status.HTTP_409_CONFLICT)
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content=_error_body("citation_integrity", "stored passage could not be verified"),
            )
        except IndexUnavailableError:
            _observe(status.HTTP_409_CONFLICT, started)
            span.set_attribute("http.status_code", status.HTTP_409_CONFLICT)
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content=_error_body("index_unavailable", "verified active index is unavailable"),
            )
        except DependencyTimeoutError:
            _observe(status.HTTP_503_SERVICE_UNAVAILABLE, started)
            span.set_attribute("http.status_code", status.HTTP_503_SERVICE_UNAVAILABLE)
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=_error_body("dependency_timeout", "retrieval dependency timed out"),
            )
        except OSError:
            _observe(503, started)
            span.set_attribute("http.status_code", 503)
            return JSONResponse(status_code=503, content=_error_body("dependency_failure", "retrieval dependency unavailable"))
        _observe(status.HTTP_200_OK, started)
        span.set_attribute("http.status_code", status.HTTP_200_OK)
        return response


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    """Render the small evidence landing page used by the HTTPS capture."""

    return (
        "<!doctype html><html><head><title>EDAI2 Retrieval</title></head>"
        "<body><main><h1>EDAI2 Retrieval</h1>"
        "<p>Verified HTTPS endpoint for the EDAI2 retrieval API.</p>"
        "<p>Service: edai2-retrieval-agent</p></main></body></html>"
    )


@app.get("/healthz", tags=["probes"])
async def healthz() -> dict[str, str]:
    """Report process liveness without checking external dependencies."""

    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/readyz", tags=["probes"])
async def readyz() -> JSONResponse:
    """Report whether the retrieval dependency has a verified active index."""

    if await get_retrieval_service().is_ready():
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready", "service": SERVICE_NAME})
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "not_ready", "service": SERVICE_NAME},
    )


@app.get("/metrics", tags=["probes"])
async def metrics() -> Response:
    """Return Prometheus metrics with no request-content labels."""

    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


__all__ = [
    "app",
    "create_retrieval_service_from_environment",
    "get_retrieval_service",
    "search",
]
