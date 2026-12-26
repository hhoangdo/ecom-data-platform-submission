"""Async, precomputed-population Section 03 drift service."""

from __future__ import annotations

import asyncio
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from typing import Awaitable, Callable, Sequence
from uuid import NAMESPACE_URL, uuid5

from .contracts import CustomerSnapshot, DriftDetectRequest, DriftDetectResponse, DriftEvidenceCitation, FeatureHealthPoint, Section03FeatureRow, TimeWindow, UtcDateTime
from .ports import FeastPort
from .section03_ingestion import VerifiedSection03


DEPENDENCY_TIMEOUT_SECONDS = 1.5
SECTION03_MANIFEST_SHA256 = "af7189d00a187e539bb777d89111d2860a97822f34c2c911adc3eadf6166f8ad"
PUBLISHED_MONITORING_END = date(2026, 5, 1)


class FeatureUnavailableError(LookupError):
    """Raised when no verified active Section 03 health source is available."""

    def __init__(self, detail: str = "verified Section 03 feature health is unavailable") -> None:
        super().__init__(f"feature_unavailable: {detail}")
        self.detail = detail

class DependencyTimeoutError(TimeoutError):
    """Raised when a dependency call passes its time limit. Timeouts are not retried."""


class DependencyFailureError(ConnectionError):
    """Raised when a published-data dependency cannot complete its read."""


@dataclass(frozen=True)
class DriftPublication:
    """The hashes, dates, cohort size and alert limits of one published feature-health dataset."""

    manifest_sha256: str
    health_sha256: str
    baseline_date: date
    monitoring_start: date
    monitoring_end: date
    window_days: int
    cohort_size: int
    warning: float
    alert: float

    @classmethod
    def from_verified(cls, bundle: VerifiedSection03) -> "DriftPublication":
        """Read the published values from the manifest of a verified Section 03 bundle."""

        health = bundle.manifest["consumer_contract"]["feature_health"]
        return cls(
            bundle.manifest_sha256, health["sha256"], date.fromisoformat(health["baseline_date"]),
            date.fromisoformat(health["monitoring_start"]), date.fromisoformat(health["monitoring_end"]),
            health["window_days"], health["cohort_size"], health["warning_threshold"], health["alert_threshold"],
        )

    def metadata(self) -> dict[str, str]:
        """Return the manifest hash and published dates as text for the readiness reply."""

        return {
            "manifest_sha256": self.manifest_sha256,
            "baseline_date": self.baseline_date.isoformat(),
            "monitoring_start": self.monitoring_start.isoformat(),
            "monitoring_end": self.monitoring_end.isoformat(),
        }


class DriftDetectionService:
    """Read fixed daily health rows without recomputing population PSI."""

    def __init__(
        self,
        feast: FeastPort | None = None,
        *,
        feature_service_version: str = "unavailable",
        baseline_date: date | None = None,
        published_monitoring_end: date | None = None,
        publication: DriftPublication | None = None,
        snapshot_lookup: Callable[[str], Awaitable[CustomerSnapshot | None]] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._feast = feast
        self._feature_service_version = feature_service_version
        self.publication = publication
        self._baseline_date = publication.baseline_date if publication else baseline_date
        self._published_monitoring_end = publication.monitoring_end if publication else published_monitoring_end or PUBLISHED_MONITORING_END
        self._snapshot_lookup = snapshot_lookup
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    async def detect(self, request: DriftDetectRequest) -> DriftDetectResponse:
        """Return a deterministic population result from published daily health rows."""

        if self._feast is None or self._baseline_date is None:
            raise FeatureUnavailableError()
        self._validate_windows(request)
        if self.publication:
            points = await self._dependency(lambda: self._feast.read_published_feature_health(
                feature_name=request.feature_name, manifest_sha256=self.publication.manifest_sha256,
                baseline_date=self._baseline_date, comparison=request.candidate_window,
            ))
        else:
            published_window = TimeWindow(
                start=datetime.combine(self._baseline_date, time.min, timezone.utc),
                end=request.candidate_window.end,
            )
            points = await self._dependency(lambda: self._feast.read_feature_health(
                feature_name=request.feature_name, window=published_window,
            ))
        baseline, selected = self._validate_published_points(points, request)
        peak = max(selected, key=lambda point: (point.psi_vs_baseline, point.monitoring_date))
        context, context_status = await self._customer_context(request)
        status = self._status(peak.psi_vs_baseline)
        observed_at = self._clock().astimezone(timezone.utc)
        identity = f"{request.model_dump_json()}:{peak.monitoring_date}:{peak.psi_vs_baseline}"
        response = DriftDetectResponse(
            request_id=uuid5(NAMESPACE_URL, identity), scope="population", feature_name=request.feature_name,
            window_days=peak.window_days, baseline_window=request.baseline_window, candidate_window=request.candidate_window,
            population_size=peak.customer_count, candidate_day_count=len(selected),
            baseline_mean=baseline.mean_value,
            candidate_mean=peak.mean_value, psi=peak.psi_vs_baseline, status=status,
            drift_detected=status != "stable", feature_service_version=self._feature_service_version,
            customer_context=context, observed_at=observed_at,
            customer_context_status=context_status, peak_monitoring_date=peak.monitoring_date,
        )
        if self.publication:
            response.evidence = DriftEvidenceCitation(
                section03_manifest_sha256=self.publication.manifest_sha256,
                feature_health_sha256=self.publication.health_sha256,
                feature_name=request.feature_name, window_days=self.publication.window_days,
                baseline_date=baseline.monitoring_date, monitoring_date=peak.monitoring_date,
                result_sha256=drift_result_hash(response),
            )
        return response

    async def _customer_context(self, request: DriftDetectRequest):
        if request.id is None:
            return None, None
        try:
            if self._snapshot_lookup:
                snapshot = await self._dependency(lambda: self._snapshot_lookup(request.id))
            else:
                row = await self.read_section03_join(request.id, request.candidate_window.end)
                snapshot = None if row is None else CustomerSnapshot(
                    **row.model_dump(exclude={"label"}), manifest_sha256=SECTION03_MANIFEST_SHA256,
                )
        except DependencyTimeoutError:
            return None, "dependency_timeout"
        except (DependencyFailureError, ValueError):
            return None, "dependency_failure"
        if snapshot is None:
            return None, "not_found"
        if self.publication and snapshot.event_timestamp > request.candidate_window.end:
            return None, "after_cutoff"
        return snapshot, "found"

    async def read_section03_join(self, id: str, as_of: UtcDateTime) -> Section03FeatureRow | None:
        """Read optional cutoff-safe context without altering the population result."""

        if self._feast is None:
            raise FeatureUnavailableError()
        return await self._dependency(lambda: self._feast.read_customer_snapshot(id=id, as_of=as_of))

    async def is_ready(self) -> bool:
        """Return readiness only for a verified active Section 03 adapter."""

        if self._feast is None:
            return False
        method = getattr(self._feast, "active_section03_manifest_hash", None)
        if not callable(method):
            return False
        try:
            expected = self.publication.manifest_sha256 if self.publication else SECTION03_MANIFEST_SHA256
            if await self._dependency(method) != expected:
                return False
            if self.publication:
                return bool(await self._dependency(self._feast.customer_lookup_ready))
            return True
        except (DependencyTimeoutError, DependencyFailureError):
            return False

    def _validate_windows(self, request: DriftDetectRequest) -> None:
        window_days = self.publication.window_days if self.publication else 7
        expected_start = datetime.combine(self._baseline_date - timedelta(days=window_days - 1), time.min, timezone.utc)
        expected_end = datetime.combine(self._baseline_date + timedelta(days=1), time.min, timezone.utc)
        if any(value.time() != time.min for value in (request.baseline_window.start, request.baseline_window.end)):
            raise ValueError("baseline_window must contain complete UTC days")
        if request.baseline_window.start != expected_start or request.baseline_window.end != expected_end:
            raise FeatureUnavailableError("baseline_window does not match the published baseline")
        candidate = request.candidate_window
        if candidate.start.time() != time.min or candidate.end.time() != time.min:
            raise ValueError("candidate_window must contain complete UTC days")
        if candidate.start.date() <= self._baseline_date:
            raise FeatureUnavailableError("candidate_window must begin after baseline_date")
        days = (candidate.end - candidate.start).days
        if not 1 <= days <= 30:
            raise ValueError("candidate_window must contain 1-30 complete UTC days")
        if candidate.end.date() - timedelta(days=1) > self._published_monitoring_end:
            raise FeatureUnavailableError("candidate_window exceeds the published monitoring range")

    def _validate_published_points(
        self,
        points: Sequence[FeatureHealthPoint],
        request: DriftDetectRequest,
    ) -> tuple[FeatureHealthPoint, list[FeatureHealthPoint]]:
        """Fail closed unless the baseline and every requested UTC day are present once."""

        assert self._baseline_date is not None
        expected_dates = [self._baseline_date] + [
            request.candidate_window.start.date() + timedelta(days=offset)
            for offset in range((request.candidate_window.end - request.candidate_window.start).days)
        ]
        points = [
            point for point in points
            if not self._baseline_date < point.monitoring_date < request.candidate_window.start.date()
        ]
        actual_dates = [point.monitoring_date for point in points]
        if actual_dates != expected_dates:
            missing = [day.isoformat() for day in expected_dates if day not in actual_dates]
            detail = f"Missing published days: {', '.join(missing)}" if missing else "Published rows do not match the requested dates"
            raise FeatureUnavailableError(detail)
        baseline = points[0]
        if baseline.customer_count <= 0 or (self.publication and baseline.customer_count != self.publication.cohort_size):
            raise FeatureUnavailableError("feature_unavailable")
        for point in points:
            if (
                point.feature_name != request.feature_name
                or point.window_days != 7
                or point.baseline_date != self._baseline_date
                or point.customer_count != baseline.customer_count
                or not math.isfinite(point.mean_value)
                or not math.isfinite(point.psi_vs_baseline)
                or point.psi_vs_baseline < 0
                or point.drift_status != self._status(point.psi_vs_baseline)
            ):
                raise FeatureUnavailableError("feature_unavailable")
        return baseline, points[1:]

    async def _dependency(self, operation):
        for attempt in range(2):
            try:
                async with asyncio.timeout(DEPENDENCY_TIMEOUT_SECONDS):
                    return await operation()
            except ConnectionError:
                if attempt == 0:
                    await asyncio.sleep(random.uniform(0.01, 0.05))
                    continue
                raise DependencyFailureError("dependency_failure") from None
            except TimeoutError:
                raise DependencyTimeoutError("dependency_timeout") from None
            except OSError:
                raise DependencyFailureError("dependency_failure") from None

    def _status(self, psi: float) -> str:
        alert = self.publication.alert if self.publication else 0.15
        warning = self.publication.warning if self.publication else 0.10
        return "alert" if psi >= alert else "warning" if psi >= warning else "stable"


def drift_result_hash(response: DriftDetectResponse) -> str:
    """Hash the drift result. Request ID, time, customer context and the evidence itself are left out."""

    payload = response.model_dump_json(exclude={
        "evidence", "observed_at", "request_id", "customer_context", "customer_context_status",
    })
    return sha256(payload.encode("utf-8")).hexdigest()


__all__ = [
    "DEPENDENCY_TIMEOUT_SECONDS", "DependencyFailureError", "DependencyTimeoutError", "DriftDetectionService",
    "DriftPublication", "FeatureUnavailableError", "PUBLISHED_MONITORING_END", "SECTION03_MANIFEST_SHA256",
    "drift_result_hash",
]
