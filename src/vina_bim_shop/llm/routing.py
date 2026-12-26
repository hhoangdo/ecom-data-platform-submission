"""Pure route-strategy boundary for support, drift, and abstention paths."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from .contracts import ChatRoute

_KNOWLEDGE = re.compile(r"\b(?:define|definition|explain|what counts|what does|runbook|data contract)\b")
_OPERATIONS = re.compile(r"\b(?:order|orders|customer|customers|frequency|feature|snapshot|cutoff|cohort|metric|baseline|runbook|contract)\b")
_MUTATION = re.compile(r"^(?:please\s+)?(?:cancel|refund|delete|create|update|activate|promote)\b")
_DRIFT = re.compile(r"\b(?:drift|psi|compar(?:e|ison)|did .+ chang(?:e|ed)|check .*(?:\d{2,4}|recently)|measure .+ change)\b")
_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_WRITTEN_RANGE = re.compile(
    rf"\b({_MONTH})\s+(\d{{1,2}})(?:,?\s+(\d{{4}}))?\s*(?:through|to|and|[-–—])\s*"
    rf"(?:(?:({_MONTH}))\s+)?(\d{{1,2}}),?\s+(\d{{4}})\b", re.IGNORECASE,
)


def comparison_dates(message: str) -> tuple[date, date] | None:
    """Read an unambiguous inclusive range written with a year."""

    iso_dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", message)
    written = list(_WRITTEN_RANGE.finditer(message))
    if len(iso_dates) == 2 and not written:
        return date.fromisoformat(iso_dates[0]), date.fromisoformat(iso_dates[1])
    if len(written) == 1 and not iso_dates:
        first_month, first_day, first_year, last_month, last_day, last_year = written[0].groups()
        first = datetime.strptime(f"{first_month} {first_day} {first_year or last_year}", "%B %d %Y")
        last = datetime.strptime(f"{last_month or first_month} {last_day} {last_year}", "%B %d %Y")
        return first.date(), last.date()
    return None


def requested_customer(message: str) -> str | None:
    """Read the customer ID the analyst asked about."""

    match = re.search(r"\bCUS-[A-Za-z0-9-]+\b", message)
    return match.group(0) if match else None


class RouteStrategy(Protocol):
    """Classify a message without reaching a model, MCP server, or database."""

    def route(self, message: str) -> ChatRoute:
        """Return the route for a message, or `abstain` when no specialist can help."""

        ...


class KeywordRouteStrategy:
    """Small deterministic contract implementation used by local tests."""

    def route(self, message: str) -> ChatRoute:
        """Select the smallest set of specialists for the requested help."""

        normalized = message.strip().lower()
        if not normalized or _MUTATION.search(normalized):
            return "abstain"
        if _DRIFT.search(normalized):
            if _KNOWLEDGE.search(normalized):
                # A runbook about how to investigate drift is a knowledge request.
                if not re.search(r"\b(?:did|compare|check|measure|calculate|what was)\b", normalized):
                    return "support"
                return "combined"
            return "drift"
        return "support" if _OPERATIONS.search(normalized) else "abstain"


def bounded_bucket(value: int) -> int:
    """Return the canonical percentage bucket.

    post: 0 <= _ < 100
    """

    return value % 100


def stable_bucket(salt: str, session_id: UUID) -> int:
    """Return the stable 0..99 experiment bucket for a salt/session pair."""

    digest = hashlib.sha256(f"{salt}:{session_id}".encode("utf-8")).hexdigest()
    return bounded_bucket(int(digest, 16))


__all__ = ["KeywordRouteStrategy", "RouteStrategy", "bounded_bucket", "stable_bucket"]
