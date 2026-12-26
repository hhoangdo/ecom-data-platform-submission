"""Protocol ports for inward-facing EDAI2 application boundaries."""

from __future__ import annotations

from datetime import date
from typing import Literal, Protocol, Sequence

from .contracts import (
    ChatRequest,
    ChatResponse,
    ChatRoute,
    FeatureHealthPoint,
    SearchMatch,
    Section03FeatureRow,
    TimeWindow,
    UtcDateTime,
    ObservedGeneration,
)


class EmbeddingPort(Protocol):
    """Encode text into finite 384-dimensional vectors."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector for each passage, in the same order."""

        ...

    async def embed_query(self, query: str) -> list[float]:
        """Return the vector of one search question, which may be encoded differently from a passage."""

        ...


class FeastPort(Protocol):
    """Read indexed documents and Section 03 feature-health data."""

    async def search_documents(
        self,
        vector: Sequence[float],
        *,
        top_k: int,
        category: str | None,
        effective_at: UtcDateTime,
    ) -> list[SearchMatch]:
        """Return the closest passages of the active index that are in effect at the given time."""

        ...

    async def get_verified_chunk(
        self,
        *,
        chunk_id: str,
        content_sha256: str,
    ) -> SearchMatch | None:
        """Return the active passage with this ID and content hash, or None when there is none."""

        ...

    async def read_feature_health(
        self,
        *,
        feature_name: str,
        window: TimeWindow,
    ) -> Sequence[FeatureHealthPoint]:
        """Return the daily health rows in the window. The end date is not included."""

        ...

    async def read_customer_snapshot(
        self,
        *,
        id: str,
        as_of: UtcDateTime,
    ) -> Section03FeatureRow | None:
        """Return the customer's latest row at or before the given time, or None."""

        ...

    async def read_published_feature_health(
        self, *, feature_name: str, manifest_sha256: str, baseline_date: date, comparison: TimeWindow,
    ) -> Sequence[FeatureHealthPoint]:
        """Return the baseline day and the comparison days, only from the given manifest."""

        ...

    async def customer_lookup_ready(self) -> bool:
        """Return True when customer snapshots can be read. An unavailable store may raise instead."""

        ...


class InferencePort(Protocol):
    """Generate through an observed self-hosted model adapter."""

    async def generate(
        self,
        messages: Sequence[dict[str, str]],
        model: str,
    ) -> ObservedGeneration:
        """Return the model's answer with its measured tokens and timings."""

        ...


class McpClientPort(Protocol):
    """Call one of the two allowlisted MCP tools."""

    async def call_tool(
        self,
        *,
        tool: Literal[
            "search_ecommerce_knowledge", "detect_customer_order_drift"
        ],
        arguments: dict[str, object],
    ) -> dict[str, object]:
        """Call the tool with these arguments and return its result as a dictionary."""

        ...


class CoordinatorAgentPort(Protocol):
    """Call a selected coordinator runtime variant."""

    async def chat(
        self,
        *,
        request: ChatRequest,
        runtime_variant: Literal["v1-primary", "v2-primary", "v1-comparison"],
        route_hint: ChatRoute,
    ) -> ChatResponse:
        """Send the question to one coordinator variant and return its reply."""

        ...


__all__ = [
    "CoordinatorAgentPort",
    "EmbeddingPort",
    "FeastPort",
    "InferencePort",
    "McpClientPort",
]
