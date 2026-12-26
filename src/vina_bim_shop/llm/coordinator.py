"""Coordinator routing through the agent gateway. Failures become an abstention, except an over-long context."""

from __future__ import annotations

import inspect
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from uuid import UUID, uuid4

from .contracts import ChatRequest, ChatResponse, GroundedClaim, ToolCallRecord
from .drift import DriftPublication, drift_result_hash
from .inference import ContextTooLargeError
from .observability import current_request_id
from .ports import CoordinatorAgentPort
from .routing import KeywordRouteStrategy, RouteStrategy, comparison_dates, requested_customer, stable_bucket
from .safety import CitationIntegrityError, inspect_message, redact_sensitive_text, verify_grounded_chat_response, verify_knowledge_match
from .telemetry import SAFETY_ACTIONS, TelemetryRecorder, active_agents, count_coordinator, count_specialists


RuntimeVariant = Literal["v1-primary", "v2-primary", "v1-comparison"]
Experiment = Literal["agent", "model"]
PROMOTED_RUNTIME: RuntimeVariant = "v1-primary"


class CommerceAgentCoordinator:
    """Use one injected coordinator A2A port and never invoke specialists directly."""

    def __init__(
        self,
        agent: CoordinatorAgentPort | None = None,
        strategy: RouteStrategy | None = None,
        *,
        experiment: Experiment | None = None,
        telemetry: TelemetryRecorder | None = None,
        publication: DriftPublication | None = None,
    ) -> None:
        self._agent = agent
        self._strategy = strategy or KeywordRouteStrategy()
        self._experiment = experiment
        self._telemetry = telemetry
        self._publication = publication

    @property
    def promoted_runtime(self) -> RuntimeVariant:
        """Return the variant that answers every question when no experiment is running."""

        return PROMOTED_RUNTIME

    async def is_ready(self) -> bool:
        """Return the agent's own readiness. A missing agent, a missing check or an error means False."""

        if self._agent is None:
            return False
        probe = getattr(self._agent, "is_ready", None)
        if probe is None:
            return False
        try:
            result = probe()
            return bool(await result) if inspect.isawaitable(result) else bool(result)
        except Exception:
            return False

    def _abstain(
        self,
        *,
        safety_action: Literal["reject", "abstain"],
        tool_calls: list[ToolCallRecord] | None = None,
        answer: str = "I cannot provide a verified answer.",
        reason: str | None = None,
    ) -> ChatResponse:
        return ChatResponse(
            request_id=uuid4(), route="abstain", answer=answer, reason=reason,
            claims=[], agent_name="commerce-coordinator", agent_version="local-facade",
            model_version="unavailable", index_version=None, tool_calls=tool_calls or [],
            safety_action=safety_action,
        )

    def _runtime_for(self, session_id: UUID) -> RuntimeVariant:
        if self._experiment == "agent":
            return self.assign_agent_experiment(session_id)
        if self._experiment == "model":
            return self.assign_model_experiment(session_id)
        return PROMOTED_RUNTIME

    def _record(self, request: ChatRequest, route: str, runtime: str, response: ChatResponse) -> ChatResponse:
        if request_id := current_request_id():
            response = response.model_copy(update={"request_id": request_id})
        SAFETY_ACTIONS.labels(safety_action=response.safety_action).inc()
        if self._telemetry is not None:
            self._telemetry.record_coordinator(
                session_id=str(request.session_id), route=route, runtime_variant=runtime,
                destination=f"coordinator-{runtime}", experiment=self._experiment or "promoted",
                response=response,
            )
        return response

    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Select one route/destination or return a typed grounded abstention."""

        decision = inspect_message(request.message)
        if decision.action == "reject":
            return self._record(request, "abstain", "none", self._abstain(safety_action="reject"))
        route = request.route if request.route != "auto" else self._strategy.route(request.message)
        runtime = self._runtime_for(request.session_id)
        clarification = None
        if route in {"drift", "combined"} and (request.route == "auto" or self._publication):
            try:
                dates = comparison_dates(request.message)
            except ValueError:
                dates = None
            if dates is None or dates[0] > dates[1]:
                clarification = "Please give the comparison start and end dates in UTC."
                if self._publication:
                    first = max(self._publication.monitoring_start, self._publication.baseline_date + timedelta(days=1))
                    clarification += f" Published comparison dates are {first} through {self._publication.monitoring_end}."
                if route == "drift":
                    return self._record(request, route, runtime, self._abstain(
                        safety_action="abstain", answer=clarification, reason="comparison_dates_required",
                    ))
        if route == "abstain":
            return self._record(request, route, runtime, self._abstain(
                safety_action="abstain", reason="unsupported_request",
                answer="I can help with operational definitions, runbooks, and measured customer order frequency drift.",
            ))
        if self._agent is None:
            return self._record(request, route, runtime, self._abstain(safety_action="abstain"))
        safe_request = request.model_copy(update={"message": redact_sensitive_text(request.message)}) if decision.action == "redact" else request
        route_hint = "support" if clarification else route
        try:
            with active_agents(route_hint):
                response = await self._agent.chat(request=safe_request, runtime_variant=runtime, route_hint=route_hint)
        except ContextTooLargeError:
            raise
        except TimeoutError:
            count_coordinator(runtime, failed=True)
            return self._record(request, route, runtime, self._abstain(
                safety_action="abstain", reason="dependency_timeout", answer="The coordinator timed out.",
            ))
        except Exception:
            count_coordinator(runtime, failed=True)
            return self._record(request, route, runtime, self._abstain(
                safety_action="abstain", reason="dependency_failure", answer="The coordinator is unavailable.",
            ))
        count_coordinator(runtime, failed=False)
        if response.agent_task_id is not None or route_hint == "combined":
            response = self._render_evidence(response, route_hint, request)
            count_specialists(route_hint, runtime, response)
        else:
            try:
                verify_grounded_chat_response(response, expected_route=route_hint)
            except CitationIntegrityError:
                response = self._abstain(safety_action="abstain", tool_calls=response.tool_calls)
        if clarification:
            response = response.model_copy(update={
                "route": route if response.claims else "abstain",
                "answer": f"{response.answer}\n\n{clarification}",
                "reason": "comparison_dates_required",
            })
        if decision.action == "redact":
            response = response.model_copy(update={"safety_action": "redact"})
        return self._record(request, route, runtime, response)

    def _render_evidence(self, response: ChatResponse, route: str, request: ChatRequest) -> ChatResponse:
        claims = []
        sections = []
        knowledge = response.knowledge_evidence
        drift = response.drift_evidence
        if route in {"support", "combined"}:
            try:
                if knowledge and knowledge.matches:
                    for match in knowledge.matches:
                        verify_knowledge_match(match)
                        citation = match.citation
                        if not citation.source_path or citation.index_version != knowledge.index_version:
                            raise CitationIntegrityError("citation_binding_mismatch")
                        if citation.category not in {"metric_definition", "runbook", "data_contract"}:
                            raise CitationIntegrityError("citation_category_mismatch")
                    claims.extend(GroundedClaim(text=match.content, citations=[match.citation]) for match in knowledge.matches)
                    sections.append("\n\n".join(match.content for match in knowledge.matches))
                elif knowledge and knowledge.abstained and knowledge.reason == "no_matching_knowledge":
                    sections.append("No matching operational knowledge was found.")
                else:
                    sections.append(_missing_result(response.tool_calls, "search_ecommerce_knowledge", "Operational knowledge"))
            except CitationIntegrityError:
                knowledge = None
                sections.append("Operational knowledge could not be verified.")
        else:
            knowledge = None
        if route in {"drift", "combined"}:
            if drift and self._verified_drift(drift, request):
                evidence = drift.evidence
                last = drift.candidate_window.end.date() - timedelta(days=1)
                text = (
                    f"For {drift.candidate_window.start.date()} through {last} UTC, compared with the "
                    f"{evidence.baseline_date} baseline, PSI peaked at {drift.psi:.6f} on "
                    f"{evidence.monitoring_date} ({drift.status}, {drift.population_size:,} customers)."
                )
                claims.append(GroundedClaim(text=text, citations=[evidence]))
                sections.append(text)
                snapshot = drift.customer_context
                if snapshot:
                    sections.append(
                        f"Customer {snapshot.id} had {snapshot.f_customer_total_orders_90d} orders in the "
                        f"90-day snapshot at {snapshot.event_timestamp.isoformat()}."
                    )
                elif drift.customer_context_status == "not_found":
                    sections.append("No customer snapshot was found for that ID.")
                elif drift.customer_context_status == "after_cutoff":
                    sections.append("No customer snapshot was available at that cutoff.")
                elif drift.customer_context_status:
                    sections.append("The customer snapshot could not be loaded.")
                elif customer := requested_customer(request.message):
                    sections.append(f"The customer snapshot for {customer} was not checked.")
            else:
                if drift:
                    sections.append("The population drift result could not be verified.")
                else:
                    sections.append(_missing_result(response.tool_calls, "detect_customer_order_drift", "Population drift"))
                drift = None
        else:
            drift = None
        return response.model_copy(update={
            "route": route if claims else "abstain", "answer": "\n\n".join(sections),
            "claims": claims, "knowledge_evidence": knowledge, "drift_evidence": drift,
            "index_version": knowledge.index_version if knowledge else None,
            "safety_action": "allow" if claims else "abstain",
        })

    def _verified_drift(self, drift, request: ChatRequest) -> bool:
        evidence = drift.evidence
        if not evidence or evidence.result_sha256 != drift_result_hash(drift):
            return False
        if evidence.feature_name != drift.feature_name or evidence.monitoring_date != drift.peak_monitoring_date:
            return False
        snapshot = drift.customer_context
        if snapshot and (snapshot.manifest_sha256 != evidence.section03_manifest_sha256
                         or snapshot.created > snapshot.event_timestamp
                         or snapshot.event_timestamp > drift.candidate_window.end
                         or snapshot.id not in request.message):
            return False
        dates = comparison_dates(request.message)
        if dates and (drift.candidate_window.start != datetime.combine(dates[0], time.min, UTC)
                      or drift.candidate_window.end != datetime.combine(dates[1] + timedelta(days=1), time.min, UTC)):
            return False
        return self._publication is None or (
            evidence.section03_manifest_sha256 == self._publication.manifest_sha256
            and evidence.feature_health_sha256 == self._publication.health_sha256
            and evidence.baseline_date == self._publication.baseline_date
        )

    def assign_agent_experiment(self, session_id: UUID) -> Literal["v1-primary", "v2-primary"]:
        """Send 10% of sessions to the v2 agent. A session always gets the same variant."""

        return "v2-primary" if stable_bucket("agent_exp_v1", session_id) >= 90 else "v1-primary"

    def assign_model_experiment(self, session_id: UUID) -> Literal["v1-primary", "v1-comparison"]:
        """Send 10% of sessions to the comparison model. A session always gets the same variant."""

        return "v1-comparison" if stable_bucket("model_exp_v1", session_id) >= 90 else "v1-primary"


def _missing_result(calls: list[ToolCallRecord], tool: str, label: str) -> str:
    outcome = next((call for call in calls if call.tool == tool and call.status != "succeeded"), None)
    if outcome and outcome.status == "timed_out":
        return f"{label} could not be loaded because the tool timed out."
    if outcome and outcome.error_code == "feature_unavailable":
        return f"{label} is unavailable for the requested dates."
    if outcome and outcome.error_code == "citation_integrity":
        return f"{label} could not be verified."
    return f"{label} is unavailable."


__all__ = ["CommerceAgentCoordinator", "PROMOTED_RUNTIME"]
