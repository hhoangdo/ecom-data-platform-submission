"""Redacted telemetry contracts for OpenTelemetry."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
from typing import TYPE_CHECKING, Mapping, Sequence

from prometheus_client import Counter, Gauge, Histogram

from .contracts import ObservedGeneration

if TYPE_CHECKING:
    from .contracts import ChatResponse

SEARCH_TOOL = "search_ecommerce_knowledge"
DRIFT_TOOL = "detect_customer_order_drift"
_SPECIALIST_TOOLS = {"support": SEARCH_TOOL, "drift": DRIFT_TOOL}
_ROUTE_SPECIALISTS = {"support": ("support",), "drift": ("drift",), "combined": ("support", "drift")}

ACTIVE_REQUESTS = Gauge("edai2_agent_active_requests", "Questions that need this agent and are not answered yet.", ("agent",))
AGENT_CALLS = Counter("edai2_agent_calls", "Agent calls.", ("agent", "agent_config"))
AGENT_FAILURES = Counter("edai2_agent_failures", "Agent calls that ended without a tool result.", ("agent", "agent_config"))
TOOL_CALLS = Counter("edai2_api_tool_calls", "Tool calls recorded by the agents.", ("tool",))
TOOL_FAILURES = Counter("edai2_api_tool_failures", "Tool calls without a verified result.", ("tool", "error_code"))
SAFETY_ACTIONS = Counter("edai2_safety_actions", "Chat answers by safety action.", ("safety_action",))
REQUEST_TOKENS = Histogram(
    "edai2_chat_request_tokens", "Model tokens used by all agents for one question.", ("kind",),
    buckets=(50, 100, 250, 500, 1000, 2000, 4000, 8000, 16000),
)
MCP_CALLS = Counter("edai2_mcp_calls", "MCP tool calls handled by the tool server.", ("tool", "status"))


def start_chat_metrics(agent_configs: Sequence[str], error_codes: Sequence[str]) -> None:
    """Create every counter at zero. Prometheus misses the first failure of a new counter."""

    for agent in ("coordinator", *_SPECIALIST_TOOLS):
        ACTIVE_REQUESTS.labels(agent=agent)
        for config in agent_configs:
            AGENT_CALLS.labels(agent=agent, agent_config=config)
            AGENT_FAILURES.labels(agent=agent, agent_config=config)
    for tool in _SPECIALIST_TOOLS.values():
        TOOL_CALLS.labels(tool=tool)
        for code in (*error_codes, "unverified_result"):
            TOOL_FAILURES.labels(tool=tool, error_code=code)
    for action in ("allow", "redact", "reject", "abstain"):
        SAFETY_ACTIONS.labels(safety_action=action)


@contextmanager
def active_agents(route: str) -> Iterator[None]:
    """Count a question as active for each agent its route needs."""

    gauges = [ACTIVE_REQUESTS.labels(agent=agent) for agent in ("coordinator", *_ROUTE_SPECIALISTS[route])]
    for gauge in gauges:
        gauge.inc()
    try:
        yield
    finally:
        for gauge in gauges:
            gauge.dec()


def count_coordinator(agent_config: str, *, failed: bool) -> None:
    """Count one coordinator call, and also one failure when it failed."""

    AGENT_CALLS.labels(agent="coordinator", agent_config=agent_config).inc()
    if failed:
        AGENT_FAILURES.labels(agent="coordinator", agent_config=agent_config).inc()


def count_specialists(route: str, agent_config: str, response: ChatResponse) -> None:
    """Count each specialist and its tool. A missing result adds one failure in one place.

    A tool that fails leaves a record. A specialist that never reached its tool leaves none.
    """

    evidence = {"support": response.knowledge_evidence, "drift": response.drift_evidence}
    for agent in _ROUTE_SPECIALISTS[route]:
        AGENT_CALLS.labels(agent=agent, agent_config=agent_config).inc()
        tool = _SPECIALIST_TOOLS[agent]
        calls = [call for call in response.tool_calls if call.tool == tool]
        failed = [call for call in calls if call.status != "succeeded"]
        TOOL_CALLS.labels(tool=tool).inc(len(calls))
        for call in failed:
            TOOL_FAILURES.labels(tool=tool, error_code=call.error_code or "dependency_failure").inc()
        if evidence[agent] is None and not failed:
            if calls:
                TOOL_FAILURES.labels(tool=tool, error_code="unverified_result").inc()
            else:
                AGENT_FAILURES.labels(agent=agent, agent_config=agent_config).inc()


@dataclass(frozen=True)
class TelemetryEvent:
    """Sanitized event metadata suitable for OpenTelemetry export."""

    name: str
    attributes: Mapping[str, str] = field(default_factory=dict)


class InMemoryTelemetrySink:
    """Deterministic test sink that stores only sanitized event metadata."""

    def __init__(self) -> None:
        self.events: list[TelemetryEvent] = []

    def record(self, event: TelemetryEvent) -> None:
        """Keep the event in memory, in the order received."""

        self.events.append(event)


class TelemetryRecorder:
    """Create correlated content-free attributes for observed inference events."""

    def __init__(self, sink: InMemoryTelemetrySink) -> None:
        self._sink = sink

    def record_generation(
        self,
        *,
        model_variant: str,
        generation: ObservedGeneration,
        messages: Sequence[dict[str, str]],
    ) -> None:
        """Record token counts, timings and a hash of the prompt, never the prompt or the answer."""

        digest = hashlib.sha256(
            "\n".join(message.get("content", "") for message in messages).encode("utf-8")
        ).hexdigest()
        self._sink.record(
            TelemetryEvent(
                name="llm.generation",
                attributes={
                    "llm.model_variant": model_variant,
                    "llm.model_version": generation.model_version,
                    "llm.input_tokens": str(generation.input_tokens),
                    "llm.output_tokens": str(generation.output_tokens),
                    "llm.total_tokens": str(generation.total_tokens),
                    "llm.ttft_ms": str(generation.ttft_ms),
                    "llm.generation_ms": str(generation.generation_ms),
                    "llm.prompt_sha256": digest,
                },
            )
        )

    def record_prompt_budget(
        self,
        *,
        input_tokens: int,
        dropped_history_group_ids: Sequence[str],
        dropped_chunk_ids: Sequence[str],
        messages: Sequence[dict[str, str]],
    ) -> None:
        """Record token/drop counts and a one-way prompt hash, never content."""

        digest = hashlib.sha256(
            "\n".join(message.get("content", "") for message in messages).encode("utf-8")
        ).hexdigest()
        self._sink.record(
            TelemetryEvent(
                name="llm.prompt_budget",
                attributes={
                    "llm.input_tokens": str(input_tokens),
                    "llm.dropped_history_groups": str(len(dropped_history_group_ids)),
                    "llm.dropped_retrieval_chunks": str(len(dropped_chunk_ids)),
                    "llm.dropped_history_group_ids_sha256": hashlib.sha256(
                        "\n".join(dropped_history_group_ids).encode("utf-8")
                    ).hexdigest(),
                    "llm.dropped_retrieval_chunk_ids_sha256": hashlib.sha256(
                        "\n".join(dropped_chunk_ids).encode("utf-8")
                    ).hexdigest(),
                    "llm.prompt_sha256": digest,
                },
            )
        )

    def record_coordinator(
        self,
        *,
        session_id: str,
        route: str,
        runtime_variant: str,
        destination: str,
        experiment: str,
        response: object,
    ) -> None:
        """Record only correlated routing, outcome, and tool metadata."""

        from .contracts import ChatResponse

        assert isinstance(response, ChatResponse)
        correlation = hashlib.sha256(session_id.encode("utf-8")).hexdigest()
        request_correlation = hashlib.sha256(str(response.request_id).encode("utf-8")).hexdigest()
        common = {
            "coordinator.session_sha256": correlation,
            "coordinator.request_sha256": request_correlation,
            "coordinator.route": route,
            "coordinator.runtime_variant": runtime_variant,
            "coordinator.destination": destination,
            "coordinator.experiment": experiment,
            "coordinator.safety_action": response.safety_action,
            "coordinator.agent_name": response.agent_name,
            "coordinator.agent_version": response.agent_version,
            "coordinator.model_version": response.model_version,
            "coordinator.index_version": response.index_version or "",
        }
        self._sink.record(TelemetryEvent(name="coordinator.agent", attributes=common))
        for call in response.tool_calls:
            self._sink.record(
                TelemetryEvent(
                    name="coordinator.tool",
                    attributes={
                        **common,
                        "coordinator.tool": call.tool,
                        "coordinator.tool_status": call.status,
                        "coordinator.tool_duration_ms": "" if call.duration_ms is None else str(call.duration_ms),
                        "coordinator.tool_error_code": call.error_code or "",
                    },
                )
            )


__all__ = [
    "InMemoryTelemetrySink", "MCP_CALLS", "REQUEST_TOKENS", "SAFETY_ACTIONS", "TelemetryEvent", "TelemetryRecorder",
    "active_agents", "count_coordinator", "count_specialists", "start_chat_metrics",
]
