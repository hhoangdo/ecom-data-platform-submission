"""Stable, dependency-light domain and API contracts for EDAI2."""

from __future__ import annotations

from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)


class ContractModel(BaseModel):
    """Base model that rejects undeclared contract fields."""

    model_config = ConfigDict(extra="forbid")


def require_utc(value: AwareDatetime) -> AwareDatetime:
    """Require an aware timestamp whose offset is exactly UTC."""

    if value.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be timezone-aware UTC")
    return value


UtcDateTime = Annotated[AwareDatetime, AfterValidator(require_utc)]
Sha256 = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
HubRevision = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{40}$")]


class ApiError(ContractModel):
    """Sanitized error envelope shared by every HTTP surface."""

    code: StrictStr
    message: StrictStr
    request_id: UUID


class KnowledgeCategory(StrEnum):
    """Allowlisted knowledge-document categories."""

    RETURNS = "returns"
    SHIPPING = "shipping"
    CANCELLATION = "cancellation"
    PAYMENTS = "payments"
    PROMOTIONS = "promotions"
    WARRANTIES = "warranties"
    PRIVACY = "privacy"
    MARKETPLACE_SUPPORT = "marketplace_support"
    METRIC_DEFINITION = "metric_definition"
    DATA_CONTRACT = "data_contract"
    RUNBOOK = "runbook"


class SearchRequest(ContractModel):
    """Bounded retrieval request with an optional effective-time filter."""

    query: Annotated[StrictStr, Field(min_length=1, max_length=2000)]
    top_k: Annotated[StrictInt, Field(ge=1, le=8)] = 4
    category: KnowledgeCategory | None = None
    effective_at: UtcDateTime | None = None


class KnowledgeCitation(ContractModel):
    """Immutable knowledge-chunk citation."""

    kind: Literal["knowledge"] = "knowledge"
    chunk_id: StrictStr
    document_id: StrictStr
    category: KnowledgeCategory
    version: StrictStr
    effective_from: UtcDateTime
    effective_to: UtcDateTime | None
    content_sha256: Sha256
    source_path: str | None = Field(default=None, exclude_if=lambda value: value is None)
    index_version: str | None = Field(default=None, exclude_if=lambda value: value is None)


class KnowledgeDocumentVersion(ContractModel):
    """One immutable, effective-dated trusted-source record."""

    source_path: Path
    source_sha256: Sha256
    document_id: StrictStr
    category: KnowledgeCategory
    version: StrictStr
    effective_from: UtcDateTime
    effective_to: UtcDateTime | None
    content: StrictStr
    content_sha256: Sha256

    @model_validator(mode="after")
    def validate_effective_window(self) -> "KnowledgeDocumentVersion":
        """Require a non-empty finite effective window."""

        if self.effective_to is not None and self.effective_from >= self.effective_to:
            raise ValueError("effective_to must be after effective_from")
        return self


class KnowledgeChunk(ContractModel):
    """One deterministic token window within an immutable document version."""

    chunk_id: Sha256
    source_sha256: Sha256
    document_id: StrictStr
    category: KnowledgeCategory
    version: StrictStr
    effective_from: UtcDateTime
    effective_to: UtcDateTime | None
    ordinal: Annotated[StrictInt, Field(ge=0)]
    token_start: Annotated[StrictInt, Field(ge=0)]
    token_end: Annotated[StrictInt, Field(gt=0)]
    content: StrictStr
    content_sha256: Sha256
    tokenizer_model: StrictStr
    tokenizer_revision: HubRevision

    @model_validator(mode="after")
    def validate_token_window(self) -> "KnowledgeChunk":
        """Require a non-empty token window."""

        if self.token_end <= self.token_start:
            raise ValueError("token_end must be after token_start")
        return self


class DriftEvidenceCitation(ContractModel):
    """Hash-bound citation for a Section 03 drift result."""

    kind: Literal["drift"] = "drift"
    section03_manifest_sha256: Sha256
    feature_health_sha256: Sha256
    feature_name: Literal["f_customer_order_frequency_7d"]
    window_days: Literal[7]
    baseline_date: date
    monitoring_date: date
    result_sha256: Sha256


GroundingCitation = Annotated[
    KnowledgeCitation | DriftEvidenceCitation,
    Field(discriminator="kind"),
]


class SearchMatch(ContractModel):
    """One ordered retrieval result."""

    content: StrictStr
    score: StrictFloat
    citation: KnowledgeCitation


class SearchResponse(ContractModel):
    """Retrieval response with explicit abstention state."""

    request_id: UUID
    index_version: StrictStr
    embedding_model: Literal["BAAI/bge-small-en-v1.5"]
    matches: list[SearchMatch]
    retrieval_ms: StrictFloat
    abstained: StrictBool
    reason: StrictStr | None


class TimeWindow(ContractModel):
    """Exclusive-end UTC time window."""

    start: UtcDateTime
    end: UtcDateTime

    @model_validator(mode="after")
    def validate_order(self) -> "TimeWindow":
        """Require a non-empty forward window."""

        if self.start >= self.end:
            raise ValueError("window start must be before end")
        return self


class CustomerFeatures(ContractModel):
    """Cutoff-safe features shared by the serving and training outputs."""

    id: StrictStr
    event_timestamp: UtcDateTime
    f_customer_total_orders_90d: StrictInt
    f_customer_paid_revenue_90d: StrictFloat
    f_customer_avg_order_value_90d: StrictFloat
    f_customer_distinct_categories_90d: StrictInt
    f_stream_views_60m: StrictInt
    f_stream_add_to_cart_60m: StrictInt
    f_stream_checkout_started_60m: StrictInt
    f_stream_order_placed_60m: StrictInt
    f_stream_cart_to_purchase_ratio_60m: StrictFloat
    created: UtcDateTime


class Section03FeatureRow(CustomerFeatures):
    """Point-in-time training row with its future-payment label."""

    label: Literal[0, 1]


class CustomerSnapshot(CustomerFeatures):
    """A feature-only read bound to the selected publication."""

    manifest_sha256: Sha256


CustomerId = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]


class FeatureHealthPoint(ContractModel):
    """One published daily feature-health observation."""

    monitoring_date: date
    feature_name: Literal["f_customer_order_frequency_7d"]
    window_days: Literal[7]
    baseline_date: date
    customer_count: StrictInt
    mean_value: StrictFloat
    psi_vs_baseline: StrictFloat
    drift_status: Literal["stable", "warning", "alert"]


class DriftDetectRequest(ContractModel):
    """Population drift request using two complete UTC windows."""

    id: CustomerId | None = None
    baseline_window: TimeWindow
    candidate_window: TimeWindow
    feature_name: Literal["f_customer_order_frequency_7d"] = (
        "f_customer_order_frequency_7d"
    )


class DriftDetectResponse(ContractModel):
    """Drift response with optional cutoff-safe customer context."""

    request_id: UUID
    scope: Literal["population"]
    feature_name: Literal["f_customer_order_frequency_7d"]
    window_days: Literal[7]
    baseline_window: TimeWindow
    candidate_window: TimeWindow
    population_size: StrictInt
    candidate_day_count: StrictInt
    baseline_mean: StrictFloat
    candidate_mean: StrictFloat
    psi: StrictFloat
    status: Literal["stable", "warning", "alert"]
    drift_detected: StrictBool
    feature_service_version: StrictStr
    customer_context: CustomerSnapshot | None
    observed_at: UtcDateTime
    peak_monitoring_date: date | None = None
    evidence: DriftEvidenceCitation | None = None
    customer_context_status: Literal[
        "found", "not_found", "after_cutoff", "dependency_timeout", "dependency_failure",
    ] | None = None


ChatRoute = Literal["support", "drift", "combined", "abstain"]


class ChatRequest(ContractModel):
    """Coordinator chat request."""

    session_id: UUID
    message: Annotated[StrictStr, Field(min_length=1, max_length=4000)]
    route: Literal["auto", "support", "drift", "combined"] = "auto"


class GroundedClaim(ContractModel):
    """One answer claim and its evidence citations."""

    text: StrictStr
    citations: list[GroundingCitation]


class ToolCallRecord(ContractModel):
    """Sanitized record of each attempted specialist tool call."""

    tool: Literal["search_ecommerce_knowledge", "detect_customer_order_drift"]
    status: Literal["succeeded", "failed", "timed_out", "rejected"]
    duration_ms: StrictFloat | None = Field(description="Null when the agent runtime did not report it.")
    error_code: StrictStr | None
    call_id: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)


class ChatResponse(ContractModel):
    """Coordinator response with grounded-claim and safety boundaries."""

    request_id: UUID
    route: ChatRoute
    answer: StrictStr
    claims: list[GroundedClaim]
    agent_name: StrictStr
    agent_version: StrictStr
    model_version: StrictStr
    index_version: StrictStr | None
    tool_calls: list[ToolCallRecord]
    safety_action: Literal["allow", "redact", "reject", "abstain"]
    reason: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    knowledge_evidence: SearchResponse | None = Field(default=None, exclude_if=lambda value: value is None)
    drift_evidence: DriftDetectResponse | None = Field(default=None, exclude_if=lambda value: value is None)
    agent_task_id: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)


class IndexBuildReport(ContractModel):
    """Candidate index inventory report."""

    index_version: StrictStr
    candidate_label: Literal["ci-bootstrap", "operations"]
    document_count: Literal[3, 8]
    document_version_count: Literal[3, 9]
    chunk_count: StrictInt
    embedding_dimension: Literal[384]
    source_sha256: dict[StrictStr, Sha256]
    version_content_sha256: dict[StrictStr, Sha256]
    chunk_content_sha256: dict[StrictStr, Sha256]
    embedding_sha256: dict[StrictStr, Sha256]
    embedding_model: Literal["BAAI/bge-small-en-v1.5"]
    embedding_revision: HubRevision
    tokenizer_model: Literal["BAAI/bge-small-en-v1.5"]
    tokenizer_revision: HubRevision
    embedding_config_sha256: Sha256 | None = Field(default=None, exclude_if=lambda value: value is None)


class IndexValidationReport(ContractModel):
    """Candidate index quality-gate report."""

    index_version: StrictStr
    recall_at_4: StrictFloat
    citation_precision: StrictFloat
    safety_pass_rate: StrictFloat
    passed: StrictBool
    failures: list[StrictStr]


class ObservedGeneration(ContractModel):
    """Sanitized generation measurement returned by an inference adapter."""

    text: StrictStr
    model_version: StrictStr
    input_tokens: StrictInt
    output_tokens: StrictInt
    total_tokens: StrictInt
    ttft_ms: StrictFloat
    generation_ms: StrictFloat
    finish_reason: Literal["stop", "length", "rejected", "error"]


class WarmupResult(ContractModel):
    """Measured model warm-up result."""

    model_version: StrictStr
    prompt_count: StrictInt
    elapsed_ms: StrictFloat
    ready: StrictBool


__all__ = [
    "ApiError",
    "ChatRequest",
    "ChatResponse",
    "ContractModel",
    "DriftDetectRequest",
    "DriftDetectResponse",
    "DriftEvidenceCitation",
    "FeatureHealthPoint",
    "GroundedClaim",
    "GroundingCitation",
    "HubRevision",
    "IndexBuildReport",
    "IndexValidationReport",
    "KnowledgeCategory",
    "KnowledgeCitation",
    "KnowledgeChunk",
    "KnowledgeDocumentVersion",
    "ObservedGeneration",
    "SearchMatch",
    "SearchRequest",
    "SearchResponse",
    "Section03FeatureRow",
    "Sha256",
    "TimeWindow",
    "ToolCallRecord",
    "UtcDateTime",
    "WarmupResult",
    "require_utc",
]
