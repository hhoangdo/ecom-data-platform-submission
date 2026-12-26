"""Serve what one chat question really used, read from its trace in Tempo.

The A/B runner asks for GET /<request ID> after each question. The gateway records every model call in Tempo.
Agents send no trace header with those calls, so they are matched by time. Ask one question at a time.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

MODEL_FIELDS = ("tools", "temperature", "served", "input_tokens", "output_tokens", "redacted", "has_email")
COORDINATOR_TOOL = "edai2__NS__"  # Only a coordinator has other agents as tools.
COORDINATOR_PATH = "/a2a/coordinator/"


class Overlap(Exception):
    """Another question ran at the same time, so model calls cannot be matched."""


def tempo_get(base_url: str, path: str, **params: str) -> dict:
    query = f"?{urlencode(params)}" if params else ""
    with urlopen(f"{base_url}{path}{query}", timeout=10) as response:
        return json.loads(response.read())


def _attributes(span: dict) -> dict[str, Any]:
    values = {}
    for item in span.get("attributes") or []:
        kind, value = next(iter(item["value"].items()))
        values[item["key"]] = int(value) if kind == "intValue" else value
    return values


def _found(answer: dict) -> list[dict]:
    return [span for trace in answer.get("traces") or [] for group in trace["spanSets"] for span in group["spans"]]


def _period(span: dict) -> tuple[int, int]:
    start = int(span["startTimeUnixNano"])
    return start, int(span["endTimeUnixNano"]) if "endTimeUnixNano" in span else start + int(span.get("durationNanos", 0))


def _covered(periods: list[tuple[int, int]]) -> float:
    """Milliseconds in which at least one period was open. Parallel calls wait for each other in the model."""
    total = reached = 0
    for start, end in sorted(periods):
        total += max(0, end - max(start, reached))
        reached = max(reached, end)
    return total / 1e6


def observe(request_id: str, get: Callable[..., dict], hourly_cost: float | None = None) -> dict | None:
    """Return the measured values, or nothing while the trace is not saved yet. A value that is unclear is left out."""

    recent = {"start": str(int(time.time()) - 3600), "end": str(int(time.time()) + 60)}
    found = get("/api/search", q=f'{{ name = "facade" && span.edai2.request_id = "{request_id}" }}', **recent).get("traces")
    if not found:
        return None
    trace_id = found[0]["traceID"]
    spans = [span for batch in get(f"/api/traces/{trace_id}")["batches"] for scope in batch["scopeSpans"] for span in scope["spans"]]
    facade = next((span for span in spans if _attributes(span).get("edai2.request_id") == request_id and span["name"] == "facade"), None)
    if facade is None:
        return None
    start, end = _period(facade)
    around = {"start": str(start // 10**9 - 600), "end": str(end // 10**9 + 1), "limit": "200"}
    questions = [_period(span) for span in _found(get("/api/search", q='{ name = "facade" }', **around))]
    if sum(other_start < end and other_end > start for other_start, other_end in questions) > 1:
        raise Overlap
    fields = ", ".join(f"span.edai2.model.{field}" for field in MODEL_FIELDS)
    answer = get("/api/search", q=f"{{ span.edai2.model.tools != nil }} | select({fields})", **around)
    calls = []
    for span in _found(answer):
        call_start, call_end = _period(span)
        if start <= call_start < end:
            values = {key.removeprefix("edai2.model."): value for key, value in _attributes(span).items()}
            calls.append({**values, "period": (call_start, call_end)})

    observed: dict[str, Any] = {"request_id": request_id, "trace_id": trace_id, "model_calls": len(calls)}
    paths = {str(_attributes(span).get("http.path", "")) for span in spans}
    if destinations := {path.strip("/").split("/")[-1] for path in paths if path.startswith(COORDINATOR_PATH)}:
        observed["destination"] = destinations.pop() if len(destinations) == 1 else "several"
    if searches := [_period(span) for span in spans if span["name"] == "retrieval.search"]:
        observed["retrieval_ms"] = sum(last - first for first, last in searches) / 1e6
    coordinator = [call for call in calls if COORDINATOR_TOOL in call["tools"]]
    for name, field in (("served_model_version", "served"), ("temperature", "temperature")):
        values = {call.get(field) for call in coordinator}
        if len(values) == 1 and None not in values:
            observed[name] = values.pop()
    if calls:
        observed["generation_ms"] = _covered([call["period"] for call in calls])
        for field in ("input_tokens", "output_tokens"):
            if all(field in call for call in calls):
                observed[field] = sum(call[field] for call in calls)
        if hourly_cost is not None:
            observed["cost"] = observed["generation_ms"] / 3_600_000 * hourly_cost
        observed["redaction_verified"] = any(call.get("redacted") == "true" for call in calls) and all(
            call.get("has_email") == "false" for call in calls
        )
    return observed


def settled(read: Callable[[], dict | None], sleep: Callable[[float], None] = time.sleep) -> dict | None:
    """Read until three answers in a row are equal, because spans arrive a few seconds late."""

    last: list[dict | None] = []
    for _ in range(12):
        last = [*last[-2:], read()]
        if len(last) == 3 and last[0] is not None and last[0] == last[1] == last[2]:
            return last[0]
        sleep(2)
    return None


def serve(port: int, get: Callable[..., dict], hourly_cost: float | None) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            try:
                request_id = str(UUID(self.path.strip("/")))
                body = settled(lambda: observe(request_id, get, hourly_cost))
                status = 200 if body else 404
                body = body or {"error": "no complete trace for this request ID"}
            except Overlap:
                status, body = 409, {"error": "another question ran at the same time"}
            except HTTPError as error:
                status, body = 502, {"error": f"Tempo answered {error.code}"}
            except ValueError:
                status, body = 400, {"error": "use a request ID"}
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args: object) -> None:
            del args

    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tempo-url", default="http://127.0.0.1:3200")
    parser.add_argument("--port", type=int, default=8095)
    parser.add_argument("--model-node-hourly-cost", type=float, help="price of the model's node for one hour")
    args = parser.parse_args()
    serve(args.port, partial(tempo_get, args.tempo_url.rstrip("/")), args.model_node_hourly_cost)
    return 0


if __name__ == "__main__":
    sys.exit(main())
