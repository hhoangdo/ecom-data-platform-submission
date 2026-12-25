"""Facade-only private A2A adapter with a fixed coordinator destination allowlist."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime, time, timedelta
from typing import Awaitable, Callable, ClassVar, Literal
from uuid import uuid4

import httpx
from opentelemetry.propagate import inject
from pydantic import BaseModel, Field

from ..contracts import ChatRequest, ChatResponse, ChatRoute, DriftDetectResponse, SearchResponse, ToolCallRecord
from ..drift import DriftPublication
from ..inference import IdempotentConnectionError
from ..routing import comparison_dates


class A2ATimeoutError(TimeoutError):
    """A selected A2A destination exceeded its locked deadline."""

    def __init__(self) -> None:
        self.duration_ms = 22000.0
        super().__init__("dependency_timeout")


class CoordinatorReply(BaseModel):
    """Structured specialist results returned in the coordinator task."""

    knowledge_evidence: SearchResponse | None = None
    drift_evidence: DriftDetectResponse | None = None
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    model_version: str = "unreported"


class KagentHttpTransport:
    """Send a blocking A2A JSON-RPC message to the selected gateway route."""

    def __init__(
        self, url: str, api_key: str, *, publication: DriftPublication | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        target = httpx.URL(url)
        if target.scheme not in {"http", "https"} or not target.host or target.userinfo or target.query or target.fragment:
            raise ValueError("EDAI2_COORDINATOR_A2A_URL must be an HTTP endpoint without credentials")
        self._url = url.rstrip("/")
        self._headers = {"Authorization": api_key if api_key.lower().startswith("bearer ") else f"Bearer {api_key}"}
        self._publication = publication
        self._http_transport = http_transport

    async def is_ready(self) -> bool:
        async with httpx.AsyncClient(transport=self._http_transport, timeout=3.0) as client:
            url = f"{self._url}/coordinator-v1-primary/.well-known/agent-card.json"
            response = await client.get(url, headers=self._headers)
            return response.is_success and bool(response.json().get("name"))

    async def __call__(self, destination: str, request: ChatRequest, route: str) -> ChatResponse:
        message_id = str(uuid4())
        instruction = {"route": route, "question": request.message}
        if route in {"drift", "combined"} and self._publication:
            dates = comparison_dates(request.message)
            if dates is None:
                raise ValueError("comparison_dates_required")
            first, last = dates
            baseline = self._publication.baseline_date
            candidate_id = re.search(r"\bCUS-[A-Za-z0-9-]+\b", request.message)
            instruction["drift_arguments"] = {
                "id": candidate_id.group(0) if candidate_id else None,
                "baseline_window": _utc_window(baseline - timedelta(days=self._publication.window_days - 1), baseline),
                "candidate_window": _utc_window(first, last),
                "feature_name": "f_customer_order_frequency_7d",
            }
        headers = self._headers.copy()
        inject(headers)
        payload = {
            "jsonrpc": "2.0", "id": message_id, "method": "message/send",
            "params": {
                "message": {"kind": "message", "role": "user", "messageId": message_id,
                            "parts": [{"kind": "text", "text": json.dumps(instruction)}]},
                "configuration": {"blocking": True},
            },
        }
        try:
            async with httpx.AsyncClient(transport=self._http_transport, timeout=22.0) as client:
                response = await client.post(f"{self._url}/{destination}/", headers=headers, json=payload)
                response.raise_for_status()
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise IdempotentConnectionError("coordinator_connect_failed") from error
        except httpx.TimeoutException as error:
            raise A2ATimeoutError() from error
        envelope = response.json()
        if envelope.get("id") != message_id or "error" in envelope:
            raise ValueError("invalid_coordinator_reply")
        task = envelope["result"]
        if task.get("status", {}).get("state") != "completed" or not task.get("id"):
            raise ValueError("coordinator_task_incomplete")
        parts = [part for artifact in task.get("artifacts", []) for part in artifact.get("parts", [])]
        if not parts:
            parts = task.get("status", {}).get("message", {}).get("parts", [])
        data = [part["data"] for part in parts if part.get("kind") == "data"]
        if len(data) == 1:
            outcome = CoordinatorReply.model_validate(data[0])
        elif not data:
            text = "".join(part["text"] for part in parts if part.get("kind") == "text").strip()
            if text.startswith("```json") and text.endswith("```"):
                text = text[7:-3].strip()
            outcome = CoordinatorReply.model_validate_json(text)
        else:
            raise ValueError("ambiguous_coordinator_reply")
        return ChatResponse(
            request_id=message_id, route=route, answer="", claims=[], agent_name="commerce-coordinator",
            agent_version=destination, model_version=outcome.model_version, index_version=None,
            tool_calls=outcome.tool_calls, safety_action="allow", agent_task_id=str(task["id"]),
            knowledge_evidence=outcome.knowledge_evidence, drift_evidence=outcome.drift_evidence,
        )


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
    ) -> None:
        self._transport = transport
        self._readiness = readiness
        self._sleep = sleep
        self._jitter = jitter

    deadline_seconds = 22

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
            raise A2ATimeoutError() from exc


__all__ = ["A2ATimeoutError", "KagentCoordinatorAdapter", "KagentHttpTransport"]
