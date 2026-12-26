"""Facade-only private A2A adapter with a fixed coordinator destination allowlist."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, time, timedelta
from typing import Awaitable, Callable, ClassVar, Literal
from uuid import uuid4

import httpx
from pydantic import ValidationError

from ..contracts import ChatRequest, ChatResponse, ChatRoute, DriftDetectResponse, SearchResponse, ToolCallRecord
from ..drift import DriftPublication
from ..inference import IdempotentConnectionError
from ..observability import current_request_id, inject_request, log_request
from ..routing import comparison_dates, requested_customer
from ..telemetry import REQUEST_TOKENS


class A2ATimeoutError(TimeoutError):
    """A selected A2A destination exceeded its locked deadline."""

    def __init__(self, deadline_seconds: float = 22.0) -> None:
        self.duration_ms = deadline_seconds * 1000
        super().__init__("dependency_timeout")


EVIDENCE_TOOLS = {
    "search_ecommerce_knowledge": ("knowledge_evidence", SearchResponse),
    "detect_customer_order_drift": ("drift_evidence", DriftDetectResponse),
}
TOOL_ERROR_CODES = ("feature_unavailable", "index_unavailable", "citation_integrity", "dependency_timeout")
HISTORY_USER = "edai2-chat"
SPECIALISTS = ("support", "drift")


class KagentHttpTransport:
    """Send one question to the coordinator and read the original tool replies it caused.

    The agents choose the tools. Evidence comes from the kagent task history, never from
    text a model wrote, so the facade can still verify every hash.
    """

    def __init__(
        self, url: str, api_key: str, *, publication: DriftPublication | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None, timeout_seconds: float = 22.0,
    ) -> None:
        target = httpx.URL(url)
        if target.scheme not in {"http", "https"} or not target.host or target.userinfo or target.query or target.fragment:
            raise ValueError("EDAI2_COORDINATOR_A2A_URL must be an HTTP endpoint without credentials")
        self._url = url.rstrip("/")
        self._history_url = str(target.copy_with(path="/a2a/history"))
        self._headers = {"Authorization": api_key if api_key.lower().startswith("bearer ") else f"Bearer {api_key}"}
        self._headers["X-User-Id"] = HISTORY_USER
        self._publication = publication
        self._http_transport = http_transport
        self._timeout_seconds = timeout_seconds

    async def is_ready(self) -> bool:
        """Return True when the promoted coordinator serves a named agent card. Connection errors are raised."""

        async with httpx.AsyncClient(transport=self._http_transport, timeout=3.0) as client:
            url = f"{self._url}/coordinator-v1-primary/.well-known/agent-card.json"
            response = await client.get(url, headers=self._headers)
            return response.is_success and bool(response.json().get("name"))

    async def __call__(self, destination: str, request: ChatRequest, route: str) -> ChatResponse:
        message_id = str(uuid4())
        request_id = current_request_id() or uuid4()
        # A client may repeat a request ID, so the session also gets a part that never repeats.
        session = f"{request_id}-{uuid4().hex[:8]}"
        instruction = {"route": route, "question": request.message}
        if route in {"drift", "combined"} and self._publication:
            dates = comparison_dates(request.message)
            if dates is None:
                raise ValueError("comparison_dates_required")
            first, last = dates
            baseline = self._publication.baseline_date
            instruction["drift_arguments"] = {
                "id": requested_customer(request.message),
                "baseline_window": _utc_window(baseline - timedelta(days=self._publication.window_days - 1), baseline),
                "candidate_window": _utc_window(first, last),
                "feature_name": "f_customer_order_frequency_7d",
            }
        headers = self._headers.copy()
        inject_request(headers, request_id)
        log_request("a2a", request_id=request_id, agent_session=session, destination=destination)
        payload = {
            "jsonrpc": "2.0", "id": message_id, "method": "message/send",
            "params": {
                "message": {"kind": "message", "role": "user", "messageId": message_id, "contextId": session,
                            "parts": [{"kind": "text", "text": json.dumps(instruction)}]},
                "configuration": {"blocking": True},
            },
        }
        try:
            async with httpx.AsyncClient(transport=self._http_transport, timeout=self._timeout_seconds) as client:
                response = await client.post(f"{self._url}/{destination}/", headers=headers, json=payload)
                response.raise_for_status()
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise IdempotentConnectionError("coordinator_connect_failed") from error
        except httpx.TimeoutException as error:
            raise A2ATimeoutError(self._timeout_seconds) from error
        envelope = response.json()
        if envelope.get("id") != message_id or "error" in envelope:
            raise ValueError("invalid_coordinator_reply")
        task = envelope["result"]
        if task.get("status", {}).get("state") != "completed" or not task.get("id"):
            raise ValueError("coordinator_task_incomplete")
        evidence, tool_calls = await self._tool_evidence(task, session)
        return ChatResponse(
            request_id=request_id, route=route, answer="", claims=[], agent_name="commerce-coordinator",
            agent_version=destination, model_version="unreported", index_version=None,
            tool_calls=tool_calls, safety_action="allow", agent_task_id=str(task["id"]), **evidence,
        )

    async def _tool_evidence(self, task: dict, question_session: str) -> tuple[dict[str, object], list[ToolCallRecord]]:
        """Collect the MCP replies that each called specialist recorded for this question.

        The gateway names a specialist's session after the question. The session ID that kagent
        reports is shared by every question, so it could return another question's evidence.
        """

        called = {
            str(part["data"].get("name")).rpartition("__NS__")[2]
            for part in _data_parts(task) if _metadata(part, "type") == "function_call"
        }
        sessions = [f"{question_session}-{agent}" for agent in SPECIALISTS if agent in called]
        async with httpx.AsyncClient(transport=self._http_transport, timeout=self._timeout_seconds) as client:
            histories = await asyncio.gather(
                *(self._session_tasks(client, session) for session in sessions), return_exceptions=True,
            )
        _record_tokens([[task], *histories])
        evidence: dict[str, object] = {}
        calls = []
        for history in histories:
            # An unreadable session leaves that specialist unverified and keeps the other one.
            if isinstance(history, Exception):
                continue
            for part in (part for item in history for part in _data_parts(item)):
                if _metadata(part, "type") != "function_response" or part["data"].get("name") not in EVIDENCE_TOOLS:
                    continue
                call, result = _tool_result(part["data"])
                calls.append(call)
                if result is not None:
                    evidence[EVIDENCE_TOOLS[call.tool][0]] = result
        return evidence, calls

    async def _session_tasks(self, client: httpx.AsyncClient, session: str) -> list[dict]:
        response = await client.get(f"{self._history_url}/{session}/tasks", headers=self._headers)
        response.raise_for_status()
        return response.json()["data"] or []


def _record_tokens(histories: list[list[dict] | BaseException]) -> None:
    """Record the tokens of one question. Skip it when any agent did not report its usage."""

    totals = {"input": 0, "output": 0}
    for history in histories:
        if isinstance(history, BaseException):
            return
        messages = [message for task in history for message in task.get("history") or []]
        usages = [usage for message in messages if (usage := _metadata(message, "usage_metadata"))]
        if not usages:
            return
        totals["input"] += sum(usage.get("promptTokenCount", 0) for usage in usages)
        totals["output"] += sum(usage.get("candidatesTokenCount", 0) for usage in usages)
    for kind, value in totals.items():
        REQUEST_TOKENS.labels(kind=kind).observe(value)


def _data_parts(task: dict) -> list[dict]:
    """List a task's structured parts once each, in the order kagent recorded them."""

    messages = [*(task.get("history") or []), (task.get("status") or {}).get("message") or {}]
    parts = [part for message in messages for part in message.get("parts") or []]
    return [part for part in parts if part.get("kind") == "data" and isinstance(part.get("data"), dict)]


def _metadata(part: dict, key: str):
    metadata = part.get("metadata") or {}
    return metadata.get(f"adk_{key}") or metadata.get(f"kagent_{key}")


def _tool_result(data: dict) -> tuple[ToolCallRecord, SearchResponse | DriftDetectResponse | None]:
    """Validate one recorded MCP reply. Only the index ID, sent once per reply, is copied back to each citation."""

    tool, response = data["name"], data.get("response") or {}
    call_id = data.get("id") or None
    output = response.get("output")
    if output is None:
        message = str(response.get("error", ""))
        code = next((code for code in TOOL_ERROR_CODES if code in message), "dependency_failure")
        status = "timed_out" if code == "dependency_timeout" else "failed"
        return ToolCallRecord(tool=tool, status=status, duration_ms=None, error_code=code, call_id=call_id), None
    model = EVIDENCE_TOOLS[tool][1]
    try:
        result = model.model_validate_json(output if isinstance(output, str) else json.dumps(output))
        if isinstance(result, SearchResponse):
            result = result.model_copy(update={"matches": [
                match if match.citation.index_version else match.model_copy(update={
                    "citation": match.citation.model_copy(update={"index_version": result.index_version}),
                })
                for match in result.matches
            ]})
    except ValidationError:
        return ToolCallRecord(
            tool=tool, status="failed", duration_ms=None, error_code="invalid_tool_result", call_id=call_id,
        ), None
    return ToolCallRecord(
        tool=tool, status="succeeded", duration_ms=None, error_code=None, call_id=call_id or str(result.request_id),
    ), result


def _utc_window(first, last) -> dict[str, str]:
    return {
        "start": datetime.combine(first, time.min, UTC).isoformat(),
        "end": datetime.combine(last + timedelta(days=1), time.min, UTC).isoformat(),
    }


class KagentCoordinatorAdapter:
    """Call exactly one selected internal coordinator destination through injection."""

    destinations: ClassVar[dict[str, str]] = {
        "v1-primary": "coordinator-v1-primary",
        "v2-primary": "coordinator-v2-primary",
        "v1-comparison": "coordinator-v1-comparison",
    }

    def __init__(
        self,
        transport: Callable[[str, ChatRequest, str], Awaitable[ChatResponse]] | None = None,
        *,
        readiness: Callable[[], Awaitable[bool]] | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        jitter: Callable[[], float] = lambda: 0.05,
        deadline_seconds: float = 22,
    ) -> None:
        self._transport = transport
        self._readiness = readiness
        self._sleep = sleep
        self._jitter = jitter
        self.deadline_seconds = deadline_seconds

    async def is_ready(self) -> bool:
        """Report ready only through an explicit dependency health hook."""

        if self._readiness is None:
            return False
        try:
            return bool(await self._readiness())
        except Exception:
            return False

    async def chat(
        self,
        *,
        request: ChatRequest,
        runtime_variant: Literal["v1-primary", "v2-primary", "v1-comparison"],
        route_hint: ChatRoute,
    ) -> ChatResponse:
        """Call the agent for this variant and retry one failed connection. Both attempts share one deadline."""

        if runtime_variant not in self.destinations:
            raise ValueError("unallowlisted_coordinator_destination")
        if self._transport is None:
            raise ConnectionError("coordinator_dependency_unavailable")
        destination = self.destinations[runtime_variant]
        try:
            async with asyncio.timeout(self.deadline_seconds):
                try:
                    return await self._transport(destination, request, route_hint)
                except IdempotentConnectionError:
                    await self._sleep(self._jitter())
                    return await self._transport(destination, request, route_hint)
        except asyncio.TimeoutError as exc:
            raise A2ATimeoutError(self.deadline_seconds) from exc


__all__ = ["A2ATimeoutError", "KagentCoordinatorAdapter", "KagentHttpTransport"]
