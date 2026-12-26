"""Fail-closed local screenshot contracts; no browser, Kubernetes, or tunnel is started here."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import quote, urlencode

import yaml
from PIL import Image, ImageDraw

from vina_bim_shop.topic22_private import (
    load_operator_inputs as load_topic22_operator_inputs,
    resource_manager_project_number,
    rest_request as topic22_rest_request,
    validate_billing_selectors as validate_topic22_billing_selectors,
)


MANIFEST_FIELDS = ("path", "width", "height", "captured_at_utc", "url_or_source", "commit_or_revision", "visible_selectors", "linked_machine_evidence", "approved_plan_sha256", "sha256", "proves", "does_not_prove")
PRIVATE_ENDPOINT_KEYS = ("agentregistry_ui", "grafana_ui", "airflow_web", "datahub_frontend")
PRIVATE_ENDPOINT_FIELDS = {"namespace", "service_name", "service_uid", "service_port", "target_port", "selector_sha256", "ready_endpoint_uids"}
TOPIC24_FORBIDDEN_MARKERS = ("postgres", "valkey", "rustfs", "builtin-agents", "builtin-tools", "public-loadbalancer", "app-sandboxagents", "remotemcpserver")
TOPIC24_RESOURCE_COLLECTIONS = ("pods", "deployments", "statefulsets", "daemonsets", "jobs", "cronjobs", "replicasets", "services", "endpointslices", "persistentvolumeclaims", "custom_resources", "nodes")
TOPIC24_OWNED_NAMESPACES = tuple(sorted(("edai2", "kagent", "ate-system", "external-secrets", "cert-manager", "keda", "ingress-nginx")))
STABLE_LABELS = ("service", "route", "agent", "tool", "model_version", "agent_config", "index_version", "status", "safety_action", "log_scope")
ALERT_FIXTURES = {
    "EDAI2ApiToolFailureHigh": {"pending": {"failure_ratio": 0.06}, "firing": {"failure_ratio": 0.06, "for_seconds": 300}},
    "EDAI2RetrievalP95High": {"pending": {"p95_seconds": 0.76}, "firing": {"p95_seconds": 0.76, "for_seconds": 300}},
    "EDAI2MemoryHigh": {"pending": {"usage_ratio": 0.91}, "firing": {"usage_ratio": 0.91, "for_seconds": 300}},
    "EDAI2DiskHigh": {"pending": {"usage_ratio": 0.81}, "firing": {"usage_ratio": 0.81, "for_seconds": 300}},
}
TRACE_FIXTURE = [
    {"span": "facade", "parent": None},
    {"span": "coordinator", "parent": "facade"},
    {"span": "llm-d", "parent": "coordinator"},
    {"span": "specialist", "parent": "coordinator"},
    {"span": "retrieval/drift API", "parent": "specialist"},
    {"span": "Feast/PostgreSQL", "parent": "retrieval/drift API"},
]
REQUIRED_VIEWS = {
    "airflow_rag_graph.png": ["Airflow title", "DAG ID rag_index_pipeline", "Graph view", "successful run state"],
    "datahub_rag_lineage.png": ["DataHub title", "RAG dataset identity", "Lineage view", "upstream and downstream nodes"],
    "kagent_retrieval_chat.png": ["kagent title", "resource support", "logical identity retrieval", "grounded answer and citation"],
    "kagent_drift_chat.png": ["kagent title", "agent drift", "population PSI/status", "feature name f_customer_order_frequency_7d"],
    "kagent_coordinator_chat.png": ["kagent title", "agent coordinator", "selected specialist route", "recorded tool call"],
    "agentregistry_agents.png": ["Agent Registry title", "retrieval", "drift", "coordinator"],
    "keda_scale.png": ["KEDA/ScaledObject context", "target name", "Ready/Active conditions", "observed replica transition"],
    "grafana_http.png": ["Grafana title", "dashboard EDAI2 HTTP", "RPS/count/failure panels", "time range"],
    "grafana_compute.png": ["Grafana title", "dashboard EDAI2 Compute", "CPU/RAM/disk/network panels", "time range"],
    "grafana_llm.png": ["Grafana title", "dashboard EDAI2 LLM", "token/RTT/TTFT/safety panels", "time range"],
    "grafana_agents.png": ["Grafana title", "dashboard EDAI2 Agents", "agent/tool call and failure panels"],
    "grafana_ab.png": ["Grafana title", "dashboard EDAI2 A-B", "both arms", "sample counts", "quality/latency panels"],
    "loki_app_logs.png": ["Loki/Grafana Explore context", "log_scope=application", "service filter", "redacted structured log rows"],
    "tempo_trace.png": ["Tempo trace context", "trace ID", "root chat span", "gateway/coordinator/specialist/MCP dependency chain"],
    "nginx_tls.png": ["HTTPS origin", "valid certificate/security indicator", "ingress host", "application title"],
    "chat_auth_rate_limit.png": ["Chat route context", "explicit authentication rejection 401", "rate-limit response 429 evidence"],
    "coverage_and_api_fixtures.png": ["Coverage report title", "total at least 91%", "API contract/fixture suite identity", "passing state"],
    "ep_bva.png": ["EP/BVA report identity", "boundary case labels", "passing totals"],
    "mutation.png": ["Mutation report identity", "classified status counts", "strict score greater than 0.80"],
    "properties_crosshair.png": ["Hypothesis and CrossHair report identities", "bounded run details", "no counterexample/passing state"],
    "gcp_billing_spend.png": ["Google Cloud Billing", "Budget and spend context", "fresh observation time", "redacted project alias"],
    "terraform_apply.png": ["Terraform apply evidence title", "successful terminal state", "exact commit/revision", "linked machine record"],
    "design_patterns.png": ["Diagram title EDAI2 Design Patterns", "pattern names", "component relationships", "readable legend"],
    "whole_course_diagram.png": ["Whole-course architecture title", "Section 03/EDAI2 boundaries", "data/control/evidence flows", "readable legend"],
    "locust_report.png": ["Locust report title", "host/scenario", "request/failure totals", "p95 and run duration"],
    "jenkins_rag_index.png": ["Jenkins job edai2-rag-index", "build number", "SUCCESS", "common full commit SHA"],
    "jenkins_retrieval_agent.png": ["Jenkins job edai2-retrieval-agent", "build number", "SUCCESS", "common full commit SHA"],
    "jenkins_drift_agent.png": ["Jenkins job edai2-drift-agent", "build number", "SUCCESS", "common full commit SHA"],
    "jenkins_coordinator.png": ["Jenkins job edai2-coordinator", "build number", "SUCCESS", "common full commit SHA"],
    "jenkins_feast_offline.png": ["Jenkins job edai2-feast-offline-writer", "build number", "SUCCESS", "common full commit SHA"],
    "jenkins_feast_online.png": ["Jenkins job edai2-feast-online-writer", "build number", "SUCCESS", "common full commit SHA"],
}
LOCKED_FILENAMES = tuple(REQUIRED_VIEWS)
# Live UIs expose real labels, not the descriptive contract phrases.  The
# manifest keeps REQUIRED_VIEWS; the writer checks these actual labels.
LIVE_VIEW_CHECKS = {
    "grafana_http.png": ["EDAI2 HTTP", "RPS", "Request count", "Failures"],
    "grafana_compute.png": ["EDAI2 Compute", "CPU", "RAM", "Disk", "Network"],
    "grafana_llm.png": ["EDAI2 LLM", "Input tokens", "Output tokens", "Total tokens", "Generation RTT", "TTFT"],
    "grafana_agents.png": ["EDAI2 Agents", "Agent calls", "MCP calls", "Tool failures"],
    "grafana_ab.png": ["EDAI2 A-B", "Agent arms", "Model arms", "Sample counts"],
    "loki_app_logs.png": ["Explore", "log_scope", "application"],
    "tempo_trace.png": ["Trace", "facade", "coordinator", "retrieval/drift API"],
    "nginx_tls.png": ["EDAI2 Retrieval", "edai2-retrieval-agent"],
    "chat_auth_rate_limit.png": ["Chat", "401", "429"],
    "jenkins_rag_index.png": ["edai2-rag-index", "SUCCESS", "4f36cb1d770586fb51bdc065ac9dce0d88b24420"],
    "jenkins_retrieval_agent.png": ["edai2-retrieval-agent", "SUCCESS", "4f36cb1d770586fb51bdc065ac9dce0d88b24420"],
    "jenkins_drift_agent.png": ["edai2-drift-agent", "SUCCESS", "4f36cb1d770586fb51bdc065ac9dce0d88b24420"],
    "jenkins_coordinator.png": ["edai2-coordinator", "SUCCESS", "4f36cb1d770586fb51bdc065ac9dce0d88b24420"],
    "jenkins_feast_offline.png": ["edai2-feast-offline-writer", "SUCCESS", "4f36cb1d770586fb51bdc065ac9dce0d88b24420"],
    "jenkins_feast_online.png": ["edai2-feast-online-writer", "SUCCESS", "4f36cb1d770586fb51bdc065ac9dce0d88b24420"],
}
TOPIC26_CAPTURES = {
    "agentregistry-agents": {
        "filename": "agentregistry_agents.png",
        "endpoint_key": "agentregistry_ui",
        "proves": "Three logical agents with versions and digest context are visible.",
        "does_not_prove": "It does not prove chat-time routing.",
    },
    "keda-scale": {
        "filename": "keda_scale.png",
        "endpoint_key": "grafana_ui",
        "proves": "KEDA replica transition with timestamps and replica identities is visible.",
        "does_not_prove": "It does not prove distinct actor placement; machine evidence does.",
    },
}
UI_SETS = {"gateway-observability": (
    "grafana_http", "grafana_compute", "grafana_llm", "grafana_agents", "grafana_ab",
    "loki_app_logs", "tempo_trace", "nginx_tls", "chat_auth_rate_limit",
)}
UI_SET_SPECS = {
    "grafana_http": ("grafana", "EDAI2 HTTP RPS/count/failure panels are visible.", "It does not prove alert transitions; telemetry fixtures do."),
    "grafana_compute": ("grafana", "EDAI2 Compute CPU/RAM/disk/network panels are visible.", "It does not prove capacity headroom."),
    "grafana_llm": ("grafana", "EDAI2 LLM generation/RTT/TTFT/safety panels are visible.", "It does not prove generation latency gates."),
    "grafana_agents": ("grafana", "EDAI2 Agents agent/tool call and failure panels are visible.", "It does not prove distinct actor placement."),
    "grafana_ab": ("grafana", "EDAI2 A-B assignment/arm dashboard is visible; final arm data lands with Topic 29.", "It does not prove the A/B decision."),
    "loki_app_logs": ("grafana", "Application log_scope rows are visible without merged system logs.", "It does not prove system log health."),
    "tempo_trace": ("grafana", "Branched Tempo trace with a single root is visible.", "It does not prove every hop latency."),
    "nginx_tls": ("retrieval", "HTTPS origin with a valid certificate indicator is visible.", "It does not prove rate limiting; the chat view does."),
    "chat_auth_rate_limit": ("chat", "401 rejection and 429 rate-limit evidence is visible.", "It does not prove accepted traffic shape."),
}
JENKINS_PAGES = {
    "jenkins_rag_index": "edai2-rag-index",
    "jenkins_retrieval_agent": "edai2-retrieval-agent",
    "jenkins_drift_agent": "edai2-drift-agent",
    "jenkins_coordinator": "edai2-coordinator",
    "jenkins_feast_offline": "edai2-feast-offline-writer",
    "jenkins_feast_online": "edai2-feast-online-writer",
}
REPORT_VIEWS = (
    "coverage_and_api_fixtures.png", "ep_bva.png", "mutation.png",
    "properties_crosshair.png", "locust_report.png",
)
LOCAL_RENDER_VIEWS = frozenset({"design_patterns.png", "whole_course_diagram.png"})
TOPIC_SCREENSHOT_SETS = {    27: (
        "grafana_http.png", "grafana_compute.png", "grafana_llm.png", "grafana_agents.png",
        "grafana_ab.png", "loki_app_logs.png", "tempo_trace.png",
        "nginx_tls.png", "chat_auth_rate_limit.png", "jenkins_rag_index.png",
        "jenkins_retrieval_agent.png", "jenkins_drift_agent.png", "jenkins_coordinator.png",
        "jenkins_feast_offline.png", "jenkins_feast_online.png",
    ),
    28: ("airflow_rag_graph.png", "datahub_rag_lineage.png"),
    29: (
        "kagent_retrieval_chat.png", "kagent_drift_chat.png", "kagent_coordinator_chat.png",
        "coverage_and_api_fixtures.png", "ep_bva.png", "mutation.png",
        "properties_crosshair.png", "locust_report.png",
    ),
}
_PNG = b"\x89PNG\r\n\x1a\n"
_SECRET = re.compile(r"(?i)(password|token|secret|api[_-]?key|customer[_-]?id|bearer|authorization|[\w.+-]+@[\w.-]+\.[a-z]{2,})")
_TELEMETRY_SECRET = re.compile(r"(?i)(password|secret|api[_-]?key|customer[_-]?id|token\s*[:=]|bearer|authorization|[\w.+-]+@[\w.-]+\.[a-z]{2,})")
_JENKINS_PAGE_SECRET = re.compile(
    r"(?i)(password\s*[:=]\s*\S|api[_-]?key\s*[:=]\s*\S|bearer\s+[A-Za-z0-9]|authorization\s*[:=]\s*\S|sk-[A-Za-z0-9-]{10,}|[\w.+-]+@[\w.-]+\.[a-z]{2,})"
)
_SECRET_KEY = re.compile(r"(?i)(password|token|secret|api[_-]?key|customer[_-]?id|bearer|authorization)")
_SECRET_VALUE = re.compile(r"(?i)(password|token|api[_-]?key|customer[_-]?id|bearer|authorization|^secret$)")
_EMAIL_VALUE = re.compile(r"(?i)[\w.+-]+@[\w.-]+\.[a-z]{2,}")
_APPROVED_SERVICE_ACCOUNT_EMAIL = r"[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com"
_ATELET_IDENTITY = "ate-system/atelet"
_APPROVED_TERRAFORM_PRINCIPAL = re.compile(rf"(?:serviceAccount:)?(?:[a-z0-9-]+\.svc\.id\.goog\[(?:edai2/edai2-[a-z-]+|(?:edai2|ate-system)/atelet)\]|{_APPROVED_SERVICE_ACCOUNT_EMAIL}|service-\d+@gs-project-accounts\.iam\.gserviceaccount\.com)", re.IGNORECASE)
_BAD_PAGE = re.compile(r"(?i)(loading|spinner|login|sign[ -]?in|error|generic|terminal)")
_TERRAFORM_ALLOWED_TYPES = {
    "google_artifact_registry_repository", "google_billing_budget", "google_container_cluster",
    "google_container_node_pool", "google_kms_crypto_key", "google_kms_crypto_key_iam_member",
    "google_kms_key_ring", "google_service_account", "google_service_account_iam_member",
    "google_storage_bucket", "google_storage_bucket_iam_member",
    "google_project_service", "google_artifact_registry_repository_iam_member",
    "google_secret_manager_secret", "google_secret_manager_secret_iam_member",
    "google_project_iam_member", "google_compute_address", "google_compute_disk",
    "google_compute_firewall", "google_compute_instance", "google_compute_network",
    "google_compute_router", "google_compute_router_nat", "google_compute_subnetwork",
}
# Each of these types may appear once, at this address only.
_TERRAFORM_SINGLE_ADDRESSES = {
    "google_project_iam_member": "google_project_iam_member.jenkins_cluster_viewer",
    "google_compute_address": "google_compute_address.ingress",
    "google_compute_disk": "module.jenkins_vm.google_compute_disk.data",
    "google_compute_firewall": "module.jenkins_vm.google_compute_firewall.iap_ssh",
    "google_compute_instance": "module.jenkins_vm.google_compute_instance.jenkins",
    "google_compute_network": "module.jenkins_vm.google_compute_network.jenkins",
    "google_compute_router": "module.jenkins_vm.google_compute_router.jenkins",
    "google_compute_router_nat": "module.jenkins_vm.google_compute_router_nat.jenkins",
    "google_compute_subnetwork": "module.jenkins_vm.google_compute_subnetwork.jenkins",
}
_TERRAFORM_SERVICES = frozenset({
    "artifactregistry.googleapis.com", "billingbudgets.googleapis.com", "cloudbilling.googleapis.com",
    "cloudkms.googleapis.com", "cloudresourcemanager.googleapis.com", "compute.googleapis.com",
    "container.googleapis.com", "iam.googleapis.com", "iap.googleapis.com", "monitoring.googleapis.com",
    "secretmanager.googleapis.com", "serviceusage.googleapis.com", "storage.googleapis.com",
})
_TERRAFORM_REPOSITORIES = frozenset({
    "edai2-rag-index", "edai2-retrieval-agent", "edai2-drift-agent", "edai2-coordinator",
    "edai2-feast-offline-writer", "edai2-feast-online-writer",
})
_SECRET_ENTRIES = frozenset({
    "edai2-platform-agentregistry", "edai2-platform-airflow", "edai2-platform-datahub",
    "edai2-platform-grafana", "edai2-platform-kagent", "edai2-platform-opensearch",
    "edai2-platform-postgres", "edai2-platform-postgres-app", "edai2-platform-redpanda",
    "edai2-platform-valkey", "edai2-ingress-chat-basic-auth", "edai2-facade-gateway-entry",
    "edai2-kagent-gateway-keys", "edai2-jenkins-controller",
})
# These accounts may read model-cache/ with their own identity.
_MODEL_CACHE_READERS = ("edai2/airflow-worker", "edai2/edai2-coordinator", "edai2/edai2-drift-agent", "edai2/edai2-model", "edai2/edai2-retrieval-agent")
_WRITABLE_PREFIXES = ("agent-substrate/", "airflow-logs/", "backups/")
_BUCKET_LIFECYCLE = {"90": ["agent-substrate/", "airflow-logs/", "backups/"]}
_TERRAFORM_ALLOWED_DATA_TYPES = {"google_project", "google_storage_project_service_account"}
_TERRAFORM_GROUPS = {
    "gke": {"google_container_cluster"},
    "node-pools": {"google_container_node_pool"},
    "artifact-registry": {"google_artifact_registry_repository"},
    "gcs": {"google_storage_bucket"},
    "kms": {"google_kms_key_ring", "google_kms_crypto_key", "google_kms_crypto_key_iam_member"},
    "iam": {"google_service_account", "google_service_account_iam_member", "google_storage_bucket_iam_member", "google_project_iam_member"},
    "secret-manager": {"google_secret_manager_secret", "google_secret_manager_secret_iam_member"},
    "jenkins-vm": {"google_compute_instance", "google_compute_disk"},
    "network": {"google_compute_network", "google_compute_subnetwork", "google_compute_firewall", "google_compute_router", "google_compute_router_nat", "google_compute_address"},
    "budget": {"google_billing_budget"},
    "project-services": {"google_project_service"},
}
_FORBIDDEN_RESOURCE_GROUPS = {
    "cloud-build": {"google_cloudbuild_trigger"},
    "load-balancer": {"google_compute_forwarding_rule", "google_compute_global_forwarding_rule"},
}


def validate_billing_selectors(markers: object, pii: object) -> tuple[list[str], list[str]]:
    """Delegate both standalone CLIs to the same selector policy."""
    return validate_topic22_billing_selectors(markers, pii)


def _canonical_inventory(inventory: dict[str, object]) -> bytes:
    return json.dumps(inventory, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def inventory_signature(inventory: dict[str, object]) -> str:
    return hashlib.sha256(_canonical_inventory(inventory)).hexdigest()


def _has_secret(value: object) -> bool:
    if isinstance(value, dict):
        return any(_SECRET.search(str(key)) or _has_secret(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_has_secret(item) for item in value)
    return isinstance(value, str) and bool(_SECRET.search(value))


def verify_model_cache(payload: dict) -> None:
    """Check that the uploaded archives are the ones in the checked-in manifest."""
    if not isinstance(payload, dict) or set(payload) != {"gcs_uri", "objects", "manifest_sha256"}:
        raise ValueError("model cache evidence is incomplete")
    manifest = (_topic24_root() / "infra/kustomize/llmd/overlays/cpu/model-cache-manifest.json").read_bytes()
    objects = payload["objects"]
    if not isinstance(objects, list) or not all(isinstance(item, dict) and str(item.get("generation", "")).isdigit() for item in objects):
        raise ValueError("every cached object needs its generation")
    recorded = [{key: value for key, value in item.items() if key != "generation"} for item in objects]
    if recorded != json.loads(manifest)["objects"] or payload["manifest_sha256"] != hashlib.sha256(manifest).hexdigest():
        raise ValueError("cached objects do not match the pinned manifest")
    if _has_secret(payload):
        raise ValueError("model cache evidence carries secret material")


_TERRAFORM_PRINCIPAL_FIELDS = {
    "google_storage_bucket_iam_member": {"member"},
    "google_kms_crypto_key_iam_member": {"member"},
    "google_service_account_iam_member": {"member", "service_account_id"},
    "google_service_account": {"email", "member"},
    "google_storage_project_service_account": {"email_address"},
    "google_artifact_registry_repository_iam_member": {"member"},
    "google_project_iam_member": {"member"},
    "google_secret_manager_secret_iam_member": {"member"},
    "google_compute_firewall": {"target_service_accounts"},
    "google_compute_instance": {"email"},
}
_EXTERNAL_SECRETS_PRINCIPAL = re.compile(r"principal://iam\.googleapis\.com/projects/\d+/locations/global/workloadIdentityPools/[a-z0-9-]+\.svc\.id\.goog/subject/ns/external-secrets/sa/external-secrets")
_MODEL_READER_PRINCIPAL = re.compile(r"principal://iam\.googleapis\.com/projects/\d+/locations/global/workloadIdentityPools/[a-z0-9-]+\.svc\.id\.goog/subject/ns/([a-z0-9-]+)/sa/([a-z0-9-]+)")
_JENKINS_EMAIL = re.compile(r"edai2-jenkins@[a-z0-9-]+\.iam\.gserviceaccount\.com")


def _model_reader_account(member: object) -> str | None:
    """Return namespace/name for an approved model-cache reader, or None."""
    match = _MODEL_READER_PRINCIPAL.fullmatch(member) if isinstance(member, str) else None
    account = "/".join(match.groups()) if match else None
    return account if account in _MODEL_CACHE_READERS else None


def _model_cache_condition(bucket: object) -> str:
    return f"resource.name.startsWith('projects/_/buckets/{bucket}/objects/model-cache/')"


def _approved_terraform_principal(resource_type: str | None, field: str, value: object) -> bool:
    if resource_type == "google_compute_firewall" and isinstance(value, list):
        return bool(value) and all(_approved_terraform_principal(resource_type, field, item) for item in value)
    if not isinstance(value, str) or resource_type not in _TERRAFORM_PRINCIPAL_FIELDS or field not in _TERRAFORM_PRINCIPAL_FIELDS[resource_type]:
        return False
    if resource_type == "google_service_account_iam_member" and field == "service_account_id":
        return bool(re.fullmatch(rf"projects/[a-z0-9-]+/serviceAccounts/{_APPROVED_SERVICE_ACCOUNT_EMAIL}", value, re.IGNORECASE))
    if resource_type == "google_secret_manager_secret_iam_member" and _EXTERNAL_SECRETS_PRINCIPAL.fullmatch(value):
        return True
    if resource_type == "google_storage_bucket_iam_member" and _model_reader_account(value):
        return True
    return bool(_APPROVED_TERRAFORM_PRINCIPAL.fullmatch(value))


def _structural_secret_manager_field(resource_type: str | None, key: str, value: object, path: tuple[str, ...]) -> bool:
    """Allow the Secret Manager entry name and module name. Neither one holds a secret value."""
    if key == "secrets":
        return bool(path) and path[-1] == "module_calls"
    if key != "secret_id" or resource_type not in {"google_secret_manager_secret", "google_secret_manager_secret_iam_member"}:
        return False
    if isinstance(value, dict):
        return set(value) == {"references"}
    return value in _SECRET_ENTRIES if isinstance(value, str) else value is True and "after_unknown" in path


def _has_unsafe_terraform_secret(value: object, *, resource_type: str | None = None, path: tuple[str, ...] = ()) -> bool:
    """Reject secrets everywhere, permitting an email only in an IAM/WI principal leaf held in memory."""
    if isinstance(value, dict):
        nested_type = value.get("type") if isinstance(value.get("type"), str) else resource_type
        for key, item in value.items():
            key_text = str(key)
            child_path = (*path, key_text)
            structural_gke_field = nested_type == "google_container_cluster" and key_text in {"binary_authorization", "secret_manager_config"}
            if _SECRET_KEY.search(key_text) and not structural_gke_field and not _structural_secret_manager_field(nested_type, key_text, item, path):
                return True
            if nested_type in _TERRAFORM_PRINCIPAL_FIELDS and key in _TERRAFORM_PRINCIPAL_FIELDS[nested_type]:
                if _approved_terraform_principal(nested_type, key, item):
                    continue
                if isinstance(item, dict) and set(item) == {"constant_value"} and _approved_terraform_principal(nested_type, key, item["constant_value"]):
                    continue
                if isinstance(item, dict) and set(item) == {"references"} and not _has_unsafe_terraform_secret(item, resource_type=nested_type, path=child_path):
                    continue
                if item is True and "after_unknown" in path:
                    continue
                # Terraform describes a list with one true or false mark per item.
                if isinstance(item, list) and all(type(mark) is bool for mark in item):
                    continue
                return True
            if _has_unsafe_terraform_secret(item, resource_type=nested_type, path=child_path):
                return True
        return False
    if isinstance(value, list):
        return any(_has_unsafe_terraform_secret(item, resource_type=resource_type, path=path) for item in value)
    if not isinstance(value, str):
        return False
    if path and path[-1] == "gsa" and "workload_identity_bindings" in path and re.fullmatch(_APPROVED_SERVICE_ACCOUNT_EMAIL, value, re.IGNORECASE):
        return False
    if path[-2:] in {("jenkins_service_account_email", "value"), ("jenkins_service_account_email", "after")} and _JENKINS_EMAIL.fullmatch(value):
        return False
    return bool(_SECRET_VALUE.search(value) or _EMAIL_VALUE.search(value))


def _has_sensitive_terraform_value(marks: object, planned: object = ...) -> bool:
    """Return true when a sensitivity mark is true, unless the plan shows that field as null.

    The provider marks some fields as sensitive even when they are unset.
    A field missing from the plan is unknown, so its mark still counts.
    """
    if marks is True:
        return planned is not None
    if isinstance(marks, dict):
        known = planned if isinstance(planned, dict) else {}
        return any(_has_sensitive_terraform_value(item, known.get(key, ...)) for key, item in marks.items())
    if isinstance(marks, list):
        known_items = planned if isinstance(planned, list) and len(planned) == len(marks) else [...] * len(marks)
        return any(_has_sensitive_terraform_value(item, value) for item, value in zip(marks, known_items))
    return False


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paged_aggregated_forwarding_rules(
    requester: Callable[[str, str, dict[str, object] | None], dict[str, object]], url: str,
) -> list[dict[str, object]]:
    """Collect every Compute aggregated-forwarding-rules page before declaring no public rule."""
    token: str | None = None
    seen: set[str] = set()
    rules: list[dict[str, object]] = []
    for _ in range(20):
        suffix = "" if token is None else ("&" if "?" in url else "?") + urlencode({"pageToken": token})
        payload = requester("GET", url + suffix, None)
        items = payload.get("items")
        if not isinstance(items, dict):
            raise ValueError("paged forwarding-rule REST response is invalid")
        for scoped in items.values():
            values = scoped.get("forwardingRules", []) if isinstance(scoped, dict) else None
            if not isinstance(values, list) or any(not isinstance(rule, dict) for rule in values):
                raise ValueError("paged forwarding-rule REST response is invalid")
            rules.extend(values)
        next_token = payload.get("nextPageToken")
        if next_token is None:
            return rules
        if not isinstance(next_token, str) or not next_token or next_token in seen:
            raise ValueError("paged forwarding-rule REST response is invalid")
        seen.add(next_token)
        token = next_token
    raise ValueError("paged forwarding-rule REST response is invalid")


def paged_aggregated_instance_group_managers(
    requester: Callable[[str, str, dict[str, object] | None], dict[str, object]], url: str,
) -> list[dict[str, object]]:
    """Collect every Compute MIG page before treating GKE pool capacity as zero."""
    token: str | None = None
    seen: set[str] = set()
    managers: list[dict[str, object]] = []
    for _ in range(20):
        suffix = "" if token is None else ("&" if "?" in url else "?") + urlencode({"pageToken": token})
        payload = requester("GET", url + suffix, None)
        items = payload.get("items")
        if not isinstance(items, dict):
            raise ValueError("paged instance-group-manager REST response is invalid")
        for scoped in items.values():
            values = scoped.get("instanceGroupManagers", []) if isinstance(scoped, dict) else None
            if not isinstance(values, list) or any(not isinstance(manager, dict) for manager in values):
                raise ValueError("paged instance-group-manager REST response is invalid")
            managers.extend(values)
        next_token = payload.get("nextPageToken")
        if next_token is None:
            return managers
        if not isinstance(next_token, str) or not next_token or next_token in seen:
            raise ValueError("paged instance-group-manager REST response is invalid")
        seen.add(next_token)
        token = next_token
    raise ValueError("paged instance-group-manager REST response is invalid")


def _one(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], dict):
        raise ValueError(f"Terraform {label} invariant is invalid")
    return value[0]


def _principal_fingerprint(value: object) -> str:
    if not isinstance(value, str) or not value or "@" not in value:
        raise ValueError("Terraform principal identity is invalid")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _service_account_fingerprint(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Terraform principal identity is invalid")
    match = re.fullmatch(r"projects/[a-z0-9-]+/serviceAccounts/(.+)", value, re.IGNORECASE)
    return _principal_fingerprint(match.group(1) if match else value)


def _terraform_jenkins_invariants(by_type: Callable[[str], list[dict[str, object]]], accounts: list[dict[str, object]]) -> str:
    """Check the Jenkins VM, its network and every access it gets. Return the fingerprint of its identity."""
    def single(kind: str) -> dict[str, object]:
        items = by_type(kind)
        if len(items) != 1 or not isinstance(items[0]["after"], dict):
            raise ValueError(f"Terraform {kind} invariant is invalid")
        return items[0]["after"]

    def index(item: dict[str, object]) -> str:
        return str(item["address"]).split("[")[-1].rstrip("]").strip("\"'")

    if len(accounts) != 1 or accounts[0].get("account_id") != "edai2-jenkins":
        raise ValueError("Terraform Jenkins identity invariant is invalid")
    project_role = single("google_project_iam_member")
    member = str(project_role.get("member"))
    if (project_role.get("role") != "roles/container.clusterViewer" or project_role.get("condition")
            or not _JENKINS_EMAIL.fullmatch(member.removeprefix("serviceAccount:"))):
        raise ValueError("Terraform project role invariant is invalid")

    vm = single("google_compute_instance")
    metadata = vm.get("metadata")
    if (vm.get("name") != "edai2-jenkins" or _one(vm.get("network_interface"), "Jenkins VM network").get("access_config")
            or f"serviceAccount:{_one(vm.get('service_account'), 'Jenkins VM identity').get('email')}" != member
            or not isinstance(metadata, dict) or metadata.get("enable-oslogin") != "TRUE"):
        raise ValueError("Terraform Jenkins VM invariant is invalid")
    firewall = single("google_compute_firewall")
    allow = _one(firewall.get("allow"), "Jenkins firewall")
    if (firewall.get("source_ranges") != ["35.235.240.0/20"] or allow.get("protocol") != "tcp" or allow.get("ports") != ["22"]
            or firewall.get("target_service_accounts") != [member.removeprefix("serviceAccount:")]):
        raise ValueError("Terraform Jenkins firewall invariant is invalid")
    if single("google_compute_network").get("auto_create_subnetworks") is not False or single("google_compute_address").get("address_type") != "EXTERNAL":
        raise ValueError("Terraform network invariant is invalid")
    for kind in ("google_compute_subnetwork", "google_compute_router", "google_compute_router_nat", "google_compute_disk"):
        single(kind)

    writers = by_type("google_artifact_registry_repository_iam_member")
    if sorted(index(item) for item in writers) != sorted(_TERRAFORM_REPOSITORIES) or any(
            not isinstance(item["after"], dict) or item["after"].get("role") != "roles/artifactregistry.writer"
            or item["after"].get("member") != member for item in writers):
        raise ValueError("Terraform registry writer invariant is invalid")

    entries = [item["after"].get("secret_id") for item in by_type("google_secret_manager_secret") if isinstance(item["after"], dict)]
    if sorted(map(str, entries)) != sorted(_SECRET_ENTRIES):
        raise ValueError("Terraform Secret Manager invariant is invalid")
    cluster_readers: list[str] = []
    jenkins_readers = 0
    for item in by_type("google_secret_manager_secret_iam_member"):
        after = item["after"]
        if not isinstance(after, dict) or after.get("role") != "roles/secretmanager.secretAccessor":
            raise ValueError("Terraform Secret Manager invariant is invalid")
        reader = after.get("member")
        if str(item["address"]).startswith("module.secrets.google_secret_manager_secret_iam_member.external_secrets["):
            # The project number is unknown in a first plan.
            if not (_EXTERNAL_SECRETS_PRINCIPAL.fullmatch(str(reader)) or (reader is None and item["after_unknown"].get("member") is True)):
                raise ValueError("Terraform Secret Manager invariant is invalid")
            cluster_readers.append(index(item))
        elif item["address"] == "module.secrets.google_secret_manager_secret_iam_member.jenkins" and reader == member:
            jenkins_readers += 1
        else:
            raise ValueError("Terraform Secret Manager invariant is invalid")
    if sorted(cluster_readers) != sorted(_SECRET_ENTRIES) or jenkins_readers != 1:
        raise ValueError("Terraform Secret Manager invariant is invalid")
    return _principal_fingerprint(member.removeprefix("serviceAccount:"))


def _terraform_invariants(resources: list[dict[str, object]], types: list[str], variables: object) -> tuple[dict[str, object], list[str]]:
    def by_type(kind: str) -> list[dict[str, object]]:
        return [item for item in resources if item["type"] == kind]

    services = by_type("google_project_service")
    service_names: set[str] = set()
    for item in services:
        after = item["after"]
        if not isinstance(after, dict) or not isinstance(after.get("service"), str) or after.get("disable_on_destroy") is not False or not isinstance(after.get("project"), str) or not after.get("project"):
            raise ValueError("Terraform project service invariant is invalid")
        service_names.add(after["service"])
    if service_names != _TERRAFORM_SERVICES or len(services) != len(_TERRAFORM_SERVICES):
        raise ValueError("Terraform project service invariant is invalid")

    cluster_items = by_type("google_container_cluster")
    if len(cluster_items) != 1:
        raise ValueError("Terraform cluster invariant is invalid")
    cluster = cluster_items[0]["after"]
    if not isinstance(cluster, dict) or cluster.get("name") != "edai2" or cluster.get("location") != "us-central1-a" or not _one(cluster.get("workload_identity_config"), "workload identity").get("workload_pool"):
        raise ValueError("Terraform cluster invariant is invalid")

    pool_facts: list[dict[str, object]] = []
    expected_pools = {"tools": ("e2-highmem-4", None, 2), "agents": ("n2-standard-8", "Intel Ice Lake", 2)}
    for item in by_type("google_container_node_pool"):
        after = item["after"]
        if not isinstance(after, dict) or after.get("name") not in expected_pools or after.get("location") != "us-central1-a" or after.get("initial_node_count") != 0 or after.get("node_count") is not None:
            raise ValueError("Terraform node pool invariant is invalid")
        name = str(after["name"])
        autoscaling, config = _one(after.get("autoscaling"), "node pool autoscaling"), _one(after.get("node_config"), "node pool config")
        machine, cpu_platform, maximum = expected_pools[name]
        if autoscaling.get("min_node_count") != 0 or autoscaling.get("max_node_count") != maximum or config.get("machine_type") != machine or config.get("min_cpu_platform") != cpu_platform or config.get("spot") or config.get("preemptible"):
            raise ValueError("Terraform node pool invariant is invalid")
        pool_facts.append({"name": name, "machine_type": machine, "spot": False, "min": 0, "max": maximum})
    if sorted(item["name"] for item in pool_facts) != sorted(expected_pools):
        raise ValueError("Terraform node pool invariant is invalid")

    buckets = by_type("google_storage_bucket")
    if len(buckets) != 1 or not isinstance(buckets[0]["after"], dict):
        raise ValueError("Terraform bucket invariant is invalid")
    bucket, bucket_unknown = buckets[0]["after"], buckets[0]["after_unknown"]
    encryption = _one(bucket.get("encryption"), "bucket CMEK")
    # A first plan does not know the key ID yet, but it does show that the bucket uses one.
    cmek = "/cryptoKeys/" in str(encryption.get("default_kms_key_name")) or bucket_unknown.get("encryption") == [{"default_kms_key_name": True}]
    lifecycle: dict[str, list[str]] = {}
    for rule in bucket.get("lifecycle_rule", []):
        if not isinstance(rule, dict):
            raise ValueError("Terraform bucket lifecycle invariant is invalid")
        action, condition = _one(rule.get("action"), "bucket lifecycle action"), _one(rule.get("condition"), "bucket lifecycle condition")
        age, prefixes = condition.get("age"), condition.get("matches_prefix")
        if action.get("type") != "Delete" or age != 90 or not isinstance(prefixes, list) or not all(isinstance(prefix, str) for prefix in prefixes):
            raise ValueError("Terraform bucket lifecycle invariant is invalid")
        lifecycle[str(age)] = sorted(prefixes)
    if lifecycle != _BUCKET_LIFECYCLE:
        raise ValueError("Terraform bucket lifecycle invariant is invalid")

    bucket_access = by_type("google_storage_bucket_iam_member")
    readers = [item for item in bucket_access if str(item["address"]).startswith("module.iam.google_storage_bucket_iam_member.model_cache[")]
    reader_accounts: list[str] = []
    for item in readers:
        after = item["after"]
        account = "edai2/" + str(item["address"]).split("[")[-1].rstrip("]").strip("\"'")
        if (not isinstance(after, dict) or after.get("role") != "roles/storage.objectViewer"
                or _one(after.get("condition"), "model cache condition").get("expression") != _model_cache_condition(after.get("bucket"))):
            raise ValueError("Terraform model cache access invariant is invalid")
        # The project number is unknown in a first plan.
        if not (_model_reader_account(after.get("member")) == account or (after.get("member") is None and item["after_unknown"].get("member") is True)):
            raise ValueError("Terraform model cache access invariant is invalid")
        reader_accounts.append(account)
    if sorted(reader_accounts) != list(_MODEL_CACHE_READERS):
        raise ValueError("Terraform model cache access invariant is invalid")

    prefix_iam = [item for item in bucket_access if item not in readers]
    prefix_fingerprints: list[str] = []
    bound_prefixes: list[str] = []
    for item in prefix_iam:
        after = item["after"]
        if not isinstance(after, dict) or after.get("role") != "roles/storage.objectUser":
            raise ValueError("Terraform prefix IAM invariant is invalid")
        condition = _one(after.get("condition"), "prefix IAM condition")
        expression = condition.get("expression")
        matched = [prefix for prefix in _WRITABLE_PREFIXES if isinstance(expression, str) and f"objects/{prefix}" in expression]
        if len(matched) != 1:
            raise ValueError("Terraform prefix IAM invariant is invalid")
        bound_prefixes.extend(matched)
        prefix_fingerprints.append(_principal_fingerprint(str(after.get("member", "")).removeprefix("serviceAccount:")))
    if sorted(bound_prefixes) != list(_WRITABLE_PREFIXES):
        raise ValueError("Terraform prefix IAM invariant is invalid")

    gsa_by_key: dict[str, str] = {}
    gsa_account_by_key: dict[str, str] = {}
    jenkins_accounts: list[dict[str, object]] = []
    for item in by_type("google_service_account"):
        after_sa = item["after"]
        address_sa = str(item.get("address", ""))
        if address_sa == "module.jenkins_vm.google_service_account.jenkins" and isinstance(after_sa, dict):
            jenkins_accounts.append(after_sa)
            continue
        if not isinstance(after_sa, dict):
            raise ValueError("Terraform workload identity invariant is invalid")
        key_sa = address_sa.split("[")[-1].rstrip("]\"'") if "[" in address_sa else ""
        key_sa = key_sa.strip("\"'")
        if key_sa not in {"retrieval", "drift", "coordinator", "workers"}:
            raise ValueError("Terraform workload identity invariant is invalid")
        if key_sa in gsa_by_key or key_sa in gsa_account_by_key:
            raise ValueError("Terraform workload identity invariant is invalid")
        email_sa = after_sa.get("email")
        account_sa = after_sa.get("account_id")
        if isinstance(email_sa, str) and "@" in email_sa:
            gsa_by_key[key_sa] = email_sa
        elif isinstance(account_sa, str) and account_sa:
            gsa_account_by_key[key_sa] = account_sa
        else:
            raise ValueError("Terraform workload identity invariant is invalid")
    if set(gsa_by_key) | set(gsa_account_by_key) != {"retrieval", "drift", "coordinator", "workers"}:
        raise ValueError("Terraform workload identity invariant is invalid")

    expected_ksa = {"retrieval": "edai2-retrieval-agent", "drift": "edai2-drift-agent", "coordinator": "edai2-coordinator", "workers": "edai2-worker"}
    wi = by_type("google_service_account_iam_member")
    wi_fingerprints: set[str] = set()
    ksa_names: set[str] = set()
    atelet_bindings = [item for item in wi if str(item.get("address", "")).endswith(".atelet_workload_identity")]
    if len(atelet_bindings) != 1 or not isinstance(atelet_bindings[0]["after"], dict):
        raise ValueError("Terraform atelet identity invariant is invalid")
    atelet = atelet_bindings[0]["after"]
    atelet_account = atelet.get("service_account_id")
    if (atelet.get("role") != "roles/iam.workloadIdentityUser"
            or not re.fullmatch(rf"serviceAccount:[^.]+\.svc\.id\.goog\[{_ATELET_IDENTITY}\]", str(atelet.get("member")))
            or not ("/edai2-coordinator@" in str(atelet_account) or (atelet_account is None and atelet_bindings[0]["after_unknown"].get("service_account_id") is True))):
        raise ValueError("Terraform atelet identity invariant is invalid")
    wi = [item for item in wi if item is not atelet_bindings[0]]
    for item in wi:
        after = item["after"]
        unknown = item.get("after_unknown") if isinstance(item.get("after_unknown"), dict) else {}
        address = str(item.get("address", ""))
        if not isinstance(after, dict) or after.get("role") != "roles/iam.workloadIdentityUser":
            raise ValueError("Terraform workload identity invariant is invalid")
        member = after.get("member")
        if not isinstance(member, str):
            raise ValueError("Terraform workload identity invariant is invalid")
        match = re.fullmatch(r"serviceAccount:[^.]+\.svc\.id\.goog\[edai2/(edai2-[a-z-]+)\]", member)
        if not match:
            raise ValueError("Terraform workload identity invariant is invalid")
        ksa_names.add(match.group(1))
        key = address.split("[")[-1].rstrip("]\"'") if "[" in address else ""
        key = key.strip("\"'")
        if key not in expected_ksa or match.group(1) != expected_ksa[key]:
            raise ValueError("Terraform workload identity invariant is invalid")
        sid = after.get("service_account_id")
        sid_unknown = unknown.get("service_account_id") is True
        if isinstance(sid, str) and sid:
            fingerprint = _service_account_fingerprint(sid)
            if key in gsa_by_key and fingerprint != _principal_fingerprint(gsa_by_key[key]):
                raise ValueError("Terraform workload identity invariant is invalid")
            if key in gsa_account_by_key and gsa_account_by_key[key] not in sid:
                raise ValueError("Terraform workload identity invariant is invalid")
            wi_fingerprints.add(fingerprint)
        elif (sid is None or sid == "") and sid_unknown and key in gsa_by_key:
            wi_fingerprints.add(_principal_fingerprint(gsa_by_key[key]))
        else:
            raise ValueError("Terraform workload identity invariant is invalid")
    if ksa_names != {"edai2-retrieval-agent", "edai2-drift-agent", "edai2-coordinator", "edai2-worker"} or len(wi_fingerprints) != 4 or not set(prefix_fingerprints).issubset(wi_fingerprints):
        raise ValueError("Terraform workload identity invariant is invalid")

    jenkins_fingerprint = _terraform_jenkins_invariants(by_type, jenkins_accounts)

    kms_members = by_type("google_kms_crypto_key_iam_member")
    if len(kms_members) != 1 or not isinstance(kms_members[0]["after"], dict) or kms_members[0]["after"].get("role") != "roles/cloudkms.cryptoKeyEncrypterDecrypter":
        raise ValueError("Terraform KMS IAM invariant is invalid")
    kms_after = kms_members[0]["after"]
    kms_unknown = kms_members[0].get("after_unknown") if isinstance(kms_members[0].get("after_unknown"), dict) else {}
    kms_member = kms_after.get("member")
    has_data_source = "google_storage_project_service_account" in types
    gcs_unknown = False
    gcs_fingerprint: str | None = None
    if isinstance(kms_member, str) and kms_member:
        gcs_fingerprint = _principal_fingerprint(kms_member.removeprefix("serviceAccount:"))
    elif (kms_member is None or kms_member == "") and kms_unknown.get("member") is True and has_data_source:
        gcs_unknown = True
        gcs_fingerprint = None
    else:
        raise ValueError("Terraform KMS IAM invariant is invalid")

    budgets = by_type("google_billing_budget")
    if len(budgets) != 1 or not isinstance(budgets[0]["after"], dict):
        raise ValueError("Terraform budget invariant is invalid")
    budget = budgets[0]["after"]
    budget_unknown = budgets[0].get("after_unknown") if isinstance(budgets[0].get("after_unknown"), dict) else {}
    amount = _one(_one(budget.get("amount"), "budget amount").get("specified_amount"), "budget specified amount")
    budget_filter_list = budget.get("budget_filter")
    filters = None
    if isinstance(budget_filter_list, list) and len(budget_filter_list) == 1 and isinstance(budget_filter_list[0], dict):
        filters = budget_filter_list[0].get("projects")
    thresholds = sorted(rule.get("threshold_percent") for rule in budget.get("threshold_rules", []) if isinstance(rule, dict))
    trial_credit = variables.get("trial_credit_vnd", {}).get("value") if isinstance(variables, dict) else None
    expected_amount = math.floor(trial_credit * 240 / 300) if isinstance(trial_credit, (int, float)) and not isinstance(trial_credit, bool) else None
    if amount.get("currency_code") != "VND" or amount.get("units") != str(expected_amount) or thresholds != [0.5, 0.75, 0.9, 1.0]:
        raise ValueError("Terraform budget invariant is invalid")
    project_filter_unknown = False
    if isinstance(filters, list) and len(filters) == 1 and re.fullmatch(r"projects/\d+", str(filters[0])):
        project_filter_unknown = False
    else:
        unknown_filter = budget_unknown.get("budget_filter")
        projects_unknown = (
            isinstance(unknown_filter, list)
            and len(unknown_filter) == 1
            and isinstance(unknown_filter[0], dict)
            and unknown_filter[0].get("projects") is True
        )
        filters_missing = filters is None or (isinstance(filters, list) and len(filters) == 0)
        # Live plans omit unknown projects from after; test uses explicit None.
        if (filters_missing or filters is None) and projects_unknown and "google_project" in types:
            project_filter_unknown = True
        else:
            raise ValueError("Terraform budget invariant is invalid")
    invariants = {
        "zone": "us-central1-a", "cluster": "edai2", "node_pools": sorted(pool_facts, key=lambda item: str(item["name"])),
        "cmek": cmek, "bucket_lifecycle": lifecycle, "prefix_iam_count": len(prefix_iam), "model_cache_readers": list(_MODEL_CACHE_READERS), "workload_identity_count": len(wi),
        "credential_entry_count": len(_SECRET_ENTRIES), "project_role_bindings": ["roles/container.clusterViewer"],
        "budget": {"currency": "VND", "amount_vnd": int(amount["units"]), "trial_credit_vnd": trial_credit, "normalized_usd": 240, "thresholds": thresholds, "project_number_filter": True},
        "project_services": sorted(service_names), "data_reads": sorted(kind for kind in types if kind in _TERRAFORM_ALLOWED_DATA_TYPES), "prohibited_resources": 0,
    }
    if project_filter_unknown:
        invariants["budget"] = {**invariants["budget"], "project_number_filter_unknown": True}
    if gcs_unknown:
        invariants["gcs_service_agent_unknown"] = True
        return invariants, sorted({*wi_fingerprints, jenkins_fingerprint})
    return invariants, sorted({*wi_fingerprints, jenkins_fingerprint, gcs_fingerprint})


def sanitize_terraform_payload(payload: object, *, required_resources: set[str], forbidden_resources: set[str] | None = None, plan_sha256: str | None = None, forecast_sha256: str | None = None, revision: str | None = None) -> dict[str, object]:
    """Validate a Terraform plan in memory and return an invariant-bound authorization record."""
    if not isinstance(payload, dict):
        raise ValueError("Terraform plan schema is unsafe")
    allowed_top_level = {"format_version", "terraform_version", "variables", "planned_values", "resource_changes", "output_changes", "resource_drift", "configuration", "prior_state", "timestamp", "errored", "applyable", "complete", "proposed_unknown", "relevant_attributes", "checks"}
    if not set(payload).issubset(allowed_top_level):
        raise ValueError("Terraform plan schema is unsafe")
    format_version = payload.get("format_version")
    if not isinstance(format_version, str) or not re.fullmatch(r"1(?:\.\d+)*", format_version) or payload.get("applyable") is not True or payload.get("complete") is not True or payload.get("errored") is not False:
        raise ValueError("Terraform plan schema is unsafe")
    if any(_has_unsafe_terraform_secret(payload.get(key, {})) for key in ("variables", "planned_values", "output_changes", "resource_drift", "configuration", "prior_state", "resource_changes", "checks", "proposed_unknown", "relevant_attributes")):
        raise ValueError("Terraform plan contains secret-looking values")
    output_changes = payload.get("output_changes", {})
    if not isinstance(output_changes, dict) or any(not isinstance(value, dict) or value.get("after_sensitive") is True or value.get("before_sensitive") is True for value in output_changes.values()):
        raise ValueError("Terraform plan contains sensitive output")
    if not isinstance(payload.get("resource_changes"), list):
        raise ValueError("Terraform plan schema is unsafe")
    changes = payload.get("resource_changes")
    if not isinstance(changes, list) or not changes:
        raise ValueError("Terraform plan has no resource changes")
    resources: list[dict[str, object]] = []
    types: list[str] = []
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("Terraform resource change is invalid")
        resource_type = change.get("type")
        address, name, mode = change.get("address"), change.get("name"), change.get("mode")
        details = change.get("change")
        forbidden_types = set().union(*(_FORBIDDEN_RESOURCE_GROUPS.get(group, set()) for group in (forbidden_resources or set())))
        if resource_type in forbidden_types:
            raise ValueError("forbidden Terraform resource")
        if resource_type not in _TERRAFORM_ALLOWED_TYPES | _TERRAFORM_ALLOWED_DATA_TYPES or _TERRAFORM_SINGLE_ADDRESSES.get(resource_type, address) != address:
            raise ValueError("unexpected Terraform resource")
        if not all(isinstance(value, str) and value for value in (address, name)) or mode not in {"managed", "data"} or not isinstance(details, dict):
            raise ValueError("Terraform resource change is invalid")
        if mode == "data" and resource_type not in _TERRAFORM_ALLOWED_DATA_TYPES:
            raise ValueError("unexpected Terraform data resource")
        if mode == "managed" and resource_type not in _TERRAFORM_ALLOWED_TYPES:
            raise ValueError("unexpected Terraform managed resource")
        if _has_sensitive_terraform_value(details.get("after_sensitive"), details.get("after")):
            raise ValueError("Terraform plan contains sensitive values")
        actions = details.get("actions")
        if actions != (["read"] if mode == "data" else ["create"]):
            raise ValueError("Terraform actions are invalid")
        types.append(resource_type)
        resources.append({"address": address, "type": resource_type, "mode": mode, "after": details.get("after"), "after_unknown": details.get("after_unknown", {}) if isinstance(details.get("after_unknown", {}), dict) else {}})
    for requirement in required_resources:
        if requirement not in _TERRAFORM_GROUPS or not (_TERRAFORM_GROUPS[requirement] & set(types)):
            raise ValueError(f"required Terraform resource group missing: {requirement}")
    invariants, principal_fingerprints = _terraform_invariants(resources, types, payload.get("variables", {}))
    hashes = (plan_sha256, forecast_sha256)
    if plan_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", plan_sha256):
        raise ValueError("Terraform authorization hashes are invalid")
    if forecast_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", forecast_sha256):
        raise ValueError("Terraform authorization hashes are invalid")
    if revision is not None and not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Terraform authorization hashes are invalid")
    return {"schema_version": 2, "result": "approved-for-operator-review", "managed_resource_count": sum(item["mode"] == "managed" for item in resources), "data_read_count": sum(item["mode"] == "data" for item in resources), "resource_types": sorted(set(types)), "invariants": invariants, "principal_fingerprints": principal_fingerprints, "plan_sha256": plan_sha256, "forecast_sha256": forecast_sha256, "revision": revision}


def _atomic_new_json(destination: Path, payload: dict[str, object]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    temporary = destination.with_name(f".{destination.name}.tmp")
    try:
        temporary.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def sanitize_terraform_plan(
    plan_path: Path,
    output: Path,
    *,
    runner: Callable[[list[str]], str] | None = None,
    required_resources: set[str],
    forbidden_resources: set[str] | None = None,
    forecast_path: Path | None = None,
    revision: str | None = None,
) -> dict[str, object]:
    """Run terraform show without writing its raw JSON, then atomically publish only sanitized data."""
    if output.exists():
        raise FileExistsError(output)
    if (forecast_path is None) != (revision is None):
        raise ValueError("Terraform authorization binding is incomplete")
    forecast_sha256: str | None = None
    if forecast_path is not None:
        if not forecast_path.is_file() or not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("Terraform authorization inputs are invalid")
        forecast_sha256 = hash_file(forecast_path)
    command = ["terraform", "show", "-json", str(plan_path)]
    if runner is None:
        def runner(command: list[str]) -> str:
            return subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8").stdout
    raw = runner(command)
    try:
        sanitized = sanitize_terraform_payload(
            json.loads(raw), required_resources=required_resources,
            forbidden_resources=forbidden_resources, plan_sha256=hash_file(plan_path),
            forecast_sha256=forecast_sha256, revision=revision,
        )
    finally:
        raw = ""
    _atomic_new_json(output, sanitized)
    return sanitized


def sanitize_private_terraform_plan(
    operator_inputs: Path,
    output: Path,
    *,
    workspace: Path,
    operator_loader: Callable[[str | Path, Path], dict[str, object]] = load_topic22_operator_inputs,
    runner: Callable[[list[str], dict[str, str]], str] | None = None,
    revision: str | None = None,
) -> dict[str, object]:
    """Sanitize only the fixed private Terraform plan named by the validated bundle; public argv never carries its path."""
    operator = operator_loader(operator_inputs, workspace)
    paths = operator.get("resolved_paths") if isinstance(operator, dict) else None
    if not isinstance(paths, dict) or not all(isinstance(paths.get(name), Path) for name in ("tf_data_dir", "gcloud_config_dir", "application_default_credentials")):
        raise ValueError("private Terraform plan bundle is invalid")
    plan = paths["tf_data_dir"] / "topic22.tfplan"
    if not plan.is_file():
        raise ValueError("private Terraform plan bundle is invalid")
    forecast = workspace / "evidence" / "04_2_llm_design" / "gke" / "cost_forecast_topic22.json"
    current_revision = _revision() if revision is None else revision
    environment = dict(os.environ)
    environment.update({"TF_DATA_DIR": str(paths["tf_data_dir"]), "CLOUDSDK_CONFIG": str(paths["gcloud_config_dir"]), "GOOGLE_APPLICATION_CREDENTIALS": str(paths["application_default_credentials"])})
    invoke = runner or (lambda command, env: subprocess.run(command, env=env, check=True, capture_output=True, text=True, encoding="utf-8").stdout)
    return sanitize_terraform_plan(
        plan, output, runner=lambda command: invoke([command[0], "-chdir=infra/terraform/edai2", *command[1:]], environment),
        required_resources={"gke", "node-pools", "artifact-registry", "gcs", "kms", "iam", "budget", "project-services", "secret-manager", "jenkins-vm", "network"},
        forbidden_resources={"cloud-build", "load-balancer"}, forecast_path=forecast, revision=current_revision,
    )


def _wrap(value: str, width: int = 92) -> list[str]:
    words, lines, current = value.split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_topic22_png(machine_evidence: dict[str, object], output: Path, *, machine_path: Path | None = None) -> None:
    """Render a wrapped, hash-bound 1600x1000 Topic 22 apply panel."""
    if not isinstance(machine_evidence, dict) or machine_evidence.get("result") != "successful":
        raise ValueError("Terraform screenshot evidence is not successful")
    revision, plan_sha = machine_evidence.get("revision"), machine_evidence.get("plan_sha256")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision) or not isinstance(plan_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", plan_sha):
        raise ValueError("Terraform screenshot evidence is not authorization-bound")
    linked_path = str(machine_path) if machine_path is not None else "<linked machine record>"
    linked_sha = hash_file(machine_path) if machine_path is not None else "<manifest SHA-256>"
    pools = machine_evidence.get("node_pools", [])
    pool_summary = ", ".join(f"{pool.get('name')} min={pool.get('min')} max={pool.get('max')}" for pool in pools if isinstance(pool, dict))
    lines = [
        "EDAI2 Topic 22 Terraform apply evidence", "Result: successful", f"Revision: {revision}",
        f"Approved plan SHA-256: {plan_sha}", f"Linked machine record: {linked_path}", f"Machine record SHA-256: {linked_sha}",
        f"Zone: {machine_evidence.get('zone')}", f"Node pools: {pool_summary}",
        f"Registries: {len(machine_evidence.get('registries', []))}", f"Workload Identity bindings: {len(machine_evidence.get('workload_identity', []))}",
        f"Forwarding rules: {machine_evidence.get('forwarding_rule_count')}",
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1600, 1000), color=(18, 34, 52))
    drawer = ImageDraw.Draw(image)
    drawer.rectangle((70, 70, 1530, 930), fill=(245, 247, 250), outline=(55, 110, 160), width=4)
    y = 110
    for line in lines:
        for wrapped in _wrap(line):
            drawer.text((120, y), wrapped, fill=(16, 44, 72))
            y += 42
        y += 7
    from PIL.PngImagePlugin import PngInfo
    metadata = PngInfo(); metadata.add_text("topic22_text", "\n".join(lines))
    image.save(output, "PNG", pnginfo=metadata)


def topic22_png_text(path: Path) -> str:
    with Image.open(path) as image:
        return str(image.info.get("topic22_text", ""))


def verify_topic22_screenshots(manifest_path: Path, root: Path, names: list[str], *, revision: str | None = None, workspace: Path | None = None) -> None:
    if names not in (["gcp_billing_spend.png", "terraform_apply.png"], ["terraform_apply.png"]):
        raise ValueError("Topic 22 screenshot set is invalid")
    entries = _validate_existing_manifest(manifest_path, root, revision or _manifest_revision(manifest_path), workspace=workspace)
    actual = {entry["path"] for entry in entries}
    if not set(names).issubset(actual):
        raise ValueError("Topic 22 screenshot is missing")


def _manifest_revision(manifest_path: Path) -> str:
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries or not isinstance(entries[0], dict):
        raise ValueError("manifest is invalid")
    revision = entries[0].get("commit_or_revision")
    if not isinstance(revision, str):
        raise ValueError("manifest revision is invalid")
    return revision


def validate_private_endpoint(inventory: dict[str, object], key: str, signature: str, verifier: Callable[[bytes, str], bool] | None = None) -> dict[str, object]:
    if key not in PRIVATE_ENDPOINT_KEYS:
        raise ValueError("unknown private endpoint")
    if not isinstance(inventory, dict) or set(inventory) != {"private_endpoints"}:
        raise ValueError("private endpoint inventory keys are stale or incomplete")
    verify = verifier or (lambda payload, supplied: hashlib.sha256(payload).hexdigest() == supplied)
    if not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{64}", signature) or not verify(_canonical_inventory(inventory), signature):
        raise ValueError("private endpoint inventory signature is invalid")
    endpoints = inventory["private_endpoints"]
    if not isinstance(endpoints, dict) or set(endpoints) != set(PRIVATE_ENDPOINT_KEYS):
        raise ValueError("private endpoint inventory keys are stale or incomplete")
    selected: dict[str, object] | None = None
    for endpoint_key, entry in endpoints.items():
        _validate_private_endpoint_entry(entry)
        if endpoint_key == key:
            selected = entry
    if selected is None:
        raise ValueError("private endpoint inventory entry is invalid")
    return selected


def _validate_private_endpoint_entry(entry: object) -> None:
    if not isinstance(entry, dict) or set(entry) != PRIVATE_ENDPOINT_FIELDS:
        raise ValueError("private endpoint inventory entry is invalid")
    text_fields = ("namespace", "service_name", "service_uid")
    if any(not isinstance(entry[name], str) or not entry[name] or len(entry[name]) > 253 for name in text_fields):
        raise ValueError("private endpoint inventory entry is invalid")
    if any(type(entry[name]) is not int or not 1 <= entry[name] <= 65535 for name in ("service_port", "target_port")):
        raise ValueError("private endpoint inventory entry is invalid")
    if not isinstance(entry["selector_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["selector_sha256"]):
        raise ValueError("private endpoint inventory entry is invalid")
    ready = entry["ready_endpoint_uids"]
    if not isinstance(ready, list) or not ready or any(not isinstance(uid, str) or not uid for uid in ready) or len(set(ready)) != len(ready):
        raise ValueError("private endpoint inventory entry is invalid")


def parse_key_list(value: object) -> list[str]:
    """Split a comma-separated flag value; refuse blank or empty input."""
    if not isinstance(value, str):
        raise ValueError("key list must be a comma-separated string")
    items = [item.strip() for item in value.split(",")]
    if not items or any(not item for item in items):
        raise ValueError("key list must not be empty")
    return items


def require_exact_keys(provided: list[str], expected: list[str], what: str) -> None:
    """Refuse absent, extra, or duplicated entries against the locked set."""
    if len(provided) != len(set(provided)) or set(provided) != set(expected):
        raise ValueError(f"{what} mismatch: absent, extra, or stale entries")


def verify_private_endpoint_inventory(payload: dict, expected_keys: list[str]) -> None:
    """Fail-closed check of the exact-key private-endpoint inventory (Topic 24)."""
    if not isinstance(payload, dict) or set(payload) != {"private_endpoints"}:
        raise ValueError("private endpoint inventory keys are stale or incomplete")
    endpoints = payload["private_endpoints"]
    if not isinstance(endpoints, dict):
        raise ValueError("private endpoint inventory keys are stale or incomplete")
    require_exact_keys(list(endpoints), list(expected_keys), "private endpoint inventory")
    for entry in endpoints.values():
        _validate_private_endpoint_entry(entry)
    if _has_secret(payload):
        raise ValueError("private endpoint inventory carries secret material")


def selector_sha256(selector: dict) -> str:
    """Canonical SHA-256 of a Service selector; order-independent."""
    if not isinstance(selector, dict) or not selector:
        raise ValueError("service selector must be a nonempty object")
    return hashlib.sha256(_canonical_inventory(selector)).hexdigest()


def load_service_bindings(path: str | Path) -> dict:
    """Load the locked five key->Service bindings contract (namespace + service only)."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("bindings"), dict):
        raise ValueError("platform service bindings contract is invalid")
    bindings = payload["bindings"]
    require_exact_keys(list(bindings), list(PRIVATE_ENDPOINT_KEYS), "platform service bindings")
    for key, entry in bindings.items():
        if not isinstance(entry, dict):
            raise ValueError(f"platform service binding is invalid for {key}")
        namespace, service = entry.get("namespace"), entry.get("service")
        if not isinstance(namespace, str) or not namespace or not isinstance(service, str) or not service:
            raise ValueError(f"platform service binding is invalid for {key}")
    return bindings


def build_private_endpoint_inventory(
    bindings: dict,
    *,
    runner: Callable[[list[str]], dict] | None = None,
) -> dict:
    """Read Service + EndpointSlices per binding; never applies anything."""
    if runner is None:
        def runner(command: list[str]) -> dict:
            raw = subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8").stdout
            return json.loads(raw)
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError("platform service bindings are invalid")
    endpoints: dict[str, dict[str, object]] = {}
    for key, binding in bindings.items():
        if not isinstance(binding, dict):
            raise ValueError(f"live platform read-back failed for {key}")
        namespace, service_name = binding.get("namespace"), binding.get("service")
        if not isinstance(namespace, str) or not namespace or not isinstance(service_name, str) or not service_name:
            raise ValueError(f"live platform read-back failed for {key}")
        try:
            service = runner(["kubectl", "get", "service", service_name, "-n", namespace, "--output", "json"])
        except Exception as error:
            raise ValueError(f"live platform read-back failed for {key}") from error
        try:
            slices = runner(["kubectl", "get", "endpointslices", "-n", namespace, "--selector", f"kubernetes.io/service-name={service_name}", "--output", "json"])
        except Exception as error:
            raise ValueError(f"live platform read-back failed for {key}") from error
        try:
            if not isinstance(service, dict) or not isinstance(service.get("metadata"), dict):
                raise ValueError(f"live platform read-back failed for {key}")
            service_uid = service["metadata"].get("uid")
            spec = service.get("spec")
            if not isinstance(spec, dict) or not isinstance(spec.get("ports"), list) or not spec["ports"]:
                raise ValueError(f"live platform read-back failed for {key}")
            first_port = spec["ports"][0]
            if not isinstance(first_port, dict):
                raise ValueError(f"live platform read-back failed for {key}")
            service_port = first_port.get("port")
            if type(service_port) is not int:
                raise ValueError(f"live platform read-back failed for {key}")
            if not isinstance(service_uid, str) or not service_uid:
                raise ValueError(f"live platform read-back failed for {key}")
            selector = spec.get("selector")
            if not isinstance(selector, dict) or not selector:
                raise ValueError(f"live platform read-back failed for {key}")
            raw_target = first_port.get("targetPort", service_port)
            if type(raw_target) is int:
                target_port = raw_target
            elif isinstance(raw_target, str) and raw_target:
                resolved: int | None = None
                items = slices.get("items") if isinstance(slices, dict) else None
                if not isinstance(items, list):
                    raise ValueError(f"live platform read-back failed for {key}")
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    for port_entry in item.get("ports", []) if isinstance(item.get("ports"), list) else []:
                        if isinstance(port_entry, dict) and port_entry.get("name") == raw_target and type(port_entry.get("port")) is int:
                            resolved = port_entry["port"]
                            break
                    if resolved is not None:
                        break
                if resolved is None:
                    # A named targetPort refers to a container port on the backing Pod(s);
                    # EndpointSlice port names mirror the Service port name, so resolve the
                    # truth from the selected Pods and fail closed when it is absent.
                    selector_query = ",".join(f"{name}={value}" for name, value in selector.items())
                    pods = runner(["kubectl", "get", "pods", "-n", namespace, "--selector", selector_query, "--output", "json"])
                    pod_items = pods.get("items") if isinstance(pods, dict) else None
                    if not isinstance(pod_items, list):
                        raise ValueError(f"live platform read-back failed for {key}")
                    for pod in pod_items:
                        if not isinstance(pod, dict):
                            continue
                        pod_spec = pod.get("spec")
                        if not isinstance(pod_spec, dict):
                            continue
                        for container in (pod_spec.get("containers") or []) + (pod_spec.get("initContainers") or []):
                            for port_entry in container.get("ports") or []:
                                if isinstance(port_entry, dict) and port_entry.get("name") == raw_target and type(port_entry.get("containerPort")) is int:
                                    resolved = port_entry["containerPort"]
                                    break
                            if resolved is not None:
                                break
                        if resolved is not None:
                            break
                if resolved is None:
                    raise ValueError(f"live platform read-back failed for {key}")
                target_port = resolved
            else:
                raise ValueError(f"live platform read-back failed for {key}")
            ready_uids: set[str] = set()
            slice_items = slices.get("items") if isinstance(slices, dict) else None
            if not isinstance(slice_items, list):
                raise ValueError(f"live platform read-back failed for {key}")
            for item in slice_items:
                if not isinstance(item, dict):
                    continue
                item_endpoints = item.get("endpoints", [])
                if not isinstance(item_endpoints, list):
                    continue
                for endpoint in item_endpoints:
                    if not isinstance(endpoint, dict):
                        continue
                    conditions = endpoint.get("conditions", {})
                    target_ref = endpoint.get("targetRef", {})
                    if (
                        isinstance(conditions, dict)
                        and conditions.get("ready") is True
                        and isinstance(target_ref, dict)
                        and isinstance(target_ref.get("uid"), str)
                        and target_ref["uid"]
                    ):
                        ready_uids.add(target_ref["uid"])
            endpoints[key] = {
                "namespace": namespace,
                "service_name": service_name,
                "service_uid": service_uid,
                "service_port": service_port,
                "target_port": target_port,
                "selector_sha256": selector_sha256(selector),
                "ready_endpoint_uids": sorted(ready_uids),
            }
        except ValueError:
            raise
        except Exception as error:
            raise ValueError(f"live platform read-back failed for {key}") from error
    inventory = {"private_endpoints": endpoints}
    verify_private_endpoint_inventory(inventory, list(bindings))
    return inventory


def _topic24_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _topic24_source_hashes() -> dict[str, str]:
    root = _topic24_root()
    source_roots = ("infra/helm/edai2", "infra/agentgateway/edai2", "infra/kustomize/llmd",
                    "infra/kagent/edai2", "infra/security/external-secrets", "infra/postgres/edai2")
    paths = [root / "scripts/qa/capture_edai2_evidence.py", root / "configs/gke/platform_service_bindings.json",
             *sorted(path for source_root in source_roots for path in (root / source_root).rglob("*") if path.is_file())]
    if not all(path.is_file() for path in paths):
        raise ValueError("Topic 24 provenance sources are incomplete")
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def _topic24_cluster_fingerprint(kubeconfig: Path, context: str) -> str:
    if not kubeconfig.is_absolute() or not kubeconfig.is_file():
        raise ValueError("absolute kubeconfig is required")
    try:
        document = yaml.safe_load(kubeconfig.read_text(encoding="utf-8")) or {}
        context_entry = next(item for item in document.get("contexts", []) if item.get("name") == context)
        cluster_name = context_entry["context"]["cluster"]
        cluster_entry = next(item for item in document.get("clusters", []) if item.get("name") == cluster_name)["cluster"]
        if not isinstance(cluster_entry.get("server"), str):
            raise ValueError("context has no Kubernetes API server")
        public_target = {"context": context, "cluster": cluster_name, "server": cluster_entry["server"],
                         "certificate_authority_sha256": hashlib.sha256(str(cluster_entry.get("certificate-authority-data", "")).encode()).hexdigest()}
        return hashlib.sha256(_canonical_inventory(public_target)).hexdigest()
    except (KeyError, StopIteration, TypeError, AttributeError, yaml.YAMLError, OSError) as error:
        raise ValueError("kubeconfig target cannot be fingerprinted") from error


def topic24_provenance(kubeconfig: Path, context: str) -> dict[str, object]:
    """Return secret-free local and target provenance for a fresh Topic 24 capture."""
    _validate_gke_target(kubeconfig, context)
    root = _topic24_root()
    hashes = _topic24_source_hashes()
    revision = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    diff = subprocess.run(["git", "-C", str(root), "diff", "--binary", "HEAD", "--", *hashes], check=True, capture_output=True).stdout
    working_tree_hash = hashlib.sha256(diff + _canonical_inventory(hashes)).hexdigest()
    return {"revision": revision, "captured_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "context": context, "cluster_fingerprint": _topic24_cluster_fingerprint(kubeconfig, context),
            "working_tree_sha256": working_tree_hash, "source_sha256": [hashes[path] for path in sorted(hashes)]}


def _sanitize_live_resource(value: object) -> object:
    if isinstance(value, dict):
        safe: dict[str, object] = {}
        for key, item in value.items():
            if key in {"data", "stringData", "env", "envFrom", "command", "args", "annotations", "imagePullSecrets"} or _SECRET.search(str(key)):
                continue
            safe[str(key)] = _sanitize_live_resource(item)
        return safe
    if isinstance(value, list):
        return [_sanitize_live_resource(item) for item in value]
    return value


def verify_cache_runtime_provenance(payload: object, *, root: Path | None = None) -> dict[str, object]:
    """Bind the model-cache marker to the checked-in manifest and initializer."""
    root = root or _topic24_root()
    manifest_path = root / "infra/kustomize/llmd/overlays/cpu/model-cache-manifest.json"
    init_path = root / "infra/kustomize/llmd/overlays/cpu/cache-init.py"
    if not isinstance(payload, dict) or set(payload) != {"schema_version", "manifest_file_sha256", "init_script_sha256", "objects"}:
        raise ValueError("live model cache provenance is incomplete")
    if not manifest_path.is_file() or not init_path.is_file():
        raise ValueError("pinned model cache provenance sources are missing")
    expected_manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    expected_script_hash = hashlib.sha256(init_path.read_bytes()).hexdigest()
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_objects = [{key: item[key] for key in ("name", "bytes", "sha256", "revision")}
                            for item in manifest["objects"] if item.get("name") == "primary"]
        if len(expected_objects) != 1:
            raise ValueError("pinned model cache manifest has no unique primary object")
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError("pinned model cache manifest is malformed") from error
    if (payload.get("schema_version") != 1 or payload.get("manifest_file_sha256") != expected_manifest_hash
            or payload.get("init_script_sha256") != expected_script_hash or payload.get("objects") != expected_objects):
        raise ValueError("live model cache provenance does not match pinned revisions and hashes")
    return {"schema_version": 1, "manifest_file_sha256": expected_manifest_hash,
            "init_script_sha256": expected_script_hash, "objects": expected_objects}


def verify_registry_platform_provenance(path: Path, expected_image_ref: str) -> str:
    """Resolve the pinned OCI index/manifest bytes to their linux/amd64 image digest."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        expected_keys = {"schema_version", "image_ref", "index_manifest_base64", "platform_manifest_base64", "config_blob_base64"}
        if not isinstance(payload, dict) or set(payload) != expected_keys or payload.get("schema_version") != 1 or payload.get("image_ref") != expected_image_ref:
            raise ValueError
        index_bytes = base64.b64decode(payload["index_manifest_base64"], validate=True)
        platform_bytes = base64.b64decode(payload["platform_manifest_base64"], validate=True)
        config_bytes = base64.b64decode(payload["config_blob_base64"], validate=True)
        index_doc, platform_doc, config_doc = (json.loads(value) for value in (index_bytes, platform_bytes, config_bytes))
        root_digest = re.search(r"@sha256:([0-9a-f]{64})$", expected_image_ref)
        if not root_digest or hashlib.sha256(index_bytes).hexdigest() != root_digest.group(1):
            raise ValueError
        descriptors = index_doc.get("manifests") if isinstance(index_doc, dict) else None
        if descriptors is not None:
            matches = [item for item in descriptors if isinstance(item, dict) and isinstance(item.get("platform"), dict)
                       and item["platform"].get("os") == "linux" and item["platform"].get("architecture") == "amd64"]
            if len(matches) != 1:
                raise ValueError
            child_digest = matches[0].get("digest")
            if child_digest != "sha256:" + hashlib.sha256(platform_bytes).hexdigest():
                raise ValueError
        else:
            if platform_bytes != index_bytes:
                raise ValueError
            child_digest = "sha256:" + hashlib.sha256(platform_bytes).hexdigest()
        config_descriptor = platform_doc.get("config", {}) if isinstance(platform_doc, dict) else {}
        if config_descriptor.get("digest") != "sha256:" + hashlib.sha256(config_bytes).hexdigest():
            raise ValueError
        if not isinstance(config_doc, dict) or config_doc.get("os") != "linux" or config_doc.get("architecture") != "amd64":
            raise ValueError
        return child_digest
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, base64.binascii.Error) as error:
        raise ValueError("registry platform digest provenance is invalid") from error


def _topic24_has_secret_material(value: object) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).replace("_", "").replace("-", "").lower()
            if normalized in {"data", "stringdata", "env", "envfrom", "command", "args", "token", "password", "secret", "authorization", "apikey"}:
                return True
            if _topic24_has_secret_material(item):
                return True
    elif isinstance(value, list):
        return any(_topic24_has_secret_material(item) for item in value)
    return False


def build_live_resource_inventory(*, runner: Callable[[list[str]], dict], namespace: str = "edai2") -> dict:
    """Read all owned runtime namespaces and nodes; omit secret-bearing fields."""
    namespaced = "pods,deployments,statefulsets,daemonsets,jobs,cronjobs,replicasets,services,endpointslices,persistentvolumeclaims"
    try:
        namespace_payload = runner(["kubectl", "get", namespaced, "--all-namespaces", "--output", "json"])
        namespace_list = runner(["kubectl", "get", "namespaces", "--output", "json"])
        node_payload = runner(["kubectl", "get", "nodes", "--output", "json"])
        api_resources = runner(["kubectl", "api-resources", "--verbs=list", "--namespaced=true", "--output", "name"])
    except Exception as error:
        raise ValueError("live namespace or node inventory read-back failed") from error
    if not isinstance(namespace_payload, dict) or not isinstance(namespace_payload.get("items"), list) or not isinstance(node_payload, dict) or not isinstance(node_payload.get("items"), list):
        raise ValueError("live namespace or node inventory is incomplete")
    if not isinstance(namespace_list, dict) or not isinstance(namespace_list.get("items"), list) or not set(TOPIC24_OWNED_NAMESPACES).issubset({item.get("metadata", {}).get("name") for item in namespace_list["items"]}):
        raise ValueError("owned namespace collection is incomplete")
    if not isinstance(api_resources, dict) or not isinstance(api_resources.get("items"), list) or any(not isinstance(name, str) for name in api_resources["items"]):
        raise ValueError("live custom-resource discovery is incomplete")
    resources: dict[str, list[dict]] = {name: [] for name in TOPIC24_RESOURCE_COLLECTIONS}
    kind_names = {"pod": "pods", "deployment": "deployments", "statefulset": "statefulsets", "daemonset": "daemonsets", "job": "jobs", "cronjob": "cronjobs", "replicaset": "replicasets", "service": "services", "endpointslice": "endpointslices", "persistentvolumeclaim": "persistentvolumeclaims"}
    for item in namespace_payload["items"]:
        if not isinstance(item, dict):
            raise ValueError("live namespace inventory contains a malformed object")
        if item.get("metadata", {}).get("namespace") not in TOPIC24_OWNED_NAMESPACES:
            continue
        collection = kind_names.get(str(item.get("kind", "")).lower())
        if collection is not None:
            resources[collection].append(_sanitize_live_resource(item))
    resources["nodes"] = [_sanitize_live_resource(item) for item in node_payload["items"] if isinstance(item, dict)]
    custom_names = sorted(name for name in api_resources["items"] if re.search(r"agent|tool|sandbox|remotemcp", name, re.IGNORECASE))
    if custom_names:
        custom_payload = runner(["kubectl", "get", ",".join(custom_names), "--all-namespaces", "--output", "json"])
        if not isinstance(custom_payload, dict) or not isinstance(custom_payload.get("items"), list):
            raise ValueError("live custom-resource inventory is incomplete")
        resources["custom_resources"] = [_sanitize_live_resource(item) for item in custom_payload["items"] if isinstance(item, dict)]
    return {"namespace": namespace, "collected_namespaces": list(TOPIC24_OWNED_NAMESPACES), "resources": resources}


def collect_runtime_cache_provenance(live_resources: dict, *, runner: Callable[[list[str]], dict]) -> dict[str, object]:
    """Read the verified marker from the ready primary pod's read-only cache."""
    pods = live_resources.get("resources", {}).get("pods", [])
    matches = []
    for pod in pods:
        metadata, spec, status = pod.get("metadata", {}), pod.get("spec", {}), pod.get("status", {})
        labels = metadata.get("labels", {}) if isinstance(metadata, dict) else {}
        containers = spec.get("containers", []) if isinstance(spec, dict) else []
        init_containers = spec.get("initContainers", []) if isinstance(spec, dict) else []
        model = any(item.get("name") == "model" and any(mount.get("mountPath") == "/models" for mount in item.get("volumeMounts", []))
                    for item in containers if isinstance(item, dict))
        cache_init = any(item.get("name") == "cache-init" for item in init_containers if isinstance(item, dict))
        statuses = status.get("initContainerStatuses", []) if isinstance(status, dict) else []
        init_succeeded = any(item.get("name") == "cache-init" and item.get("state", {}).get("terminated", {}).get("exitCode") == 0
                             for item in statuses if isinstance(item, dict))
        container_statuses = status.get("containerStatuses", []) if isinstance(status, dict) else []
        model_ready = any(item.get("name") == "model" and item.get("ready") is True for item in container_statuses if isinstance(item, dict))
        if labels.get("app") == "llmd-primary" and model and cache_init and init_succeeded and model_ready:
            matches.append(str(metadata.get("name", "")))
    if len(matches) != 1 or not matches[0]:
        raise ValueError("live model cache provenance pod is missing or ambiguous")
    try:
        marker = runner(["kubectl", "exec", "-n", "edai2", f"pod/{matches[0]}", "-c", "model", "--", "cat", "/models/.edai2-cache-provenance.json"])
    except Exception as error:
        raise ValueError("live model cache provenance read-back failed") from error
    return verify_cache_runtime_provenance(marker)


def _topic24_retained_store(metadata: dict) -> bool:
    if metadata.get("namespace") != "edai2":
        return False
    release = metadata.get("labels", {}).get("app.kubernetes.io/instance")
    pattern = {"postgres": r"(?:data-)?postgres-postgresql(?:-hl|-\d+)?",
               "valkey": r"(?:(?:valkey-data-)?valkey-primary(?:-\d+)?|valkey-headless)"}.get(release)
    return bool(pattern and re.fullmatch(pattern, metadata.get("name", "")))


def topic24_workload_provenance(live_resources: dict, *, cache_marker: dict, root: Path | None = None) -> dict[str, object]:
    resources = live_resources.get("resources") if isinstance(live_resources, dict) else None
    if not isinstance(resources, dict):
        raise ValueError("live resource inventory is incomplete")
    pods, pvcs = resources.get("pods"), resources.get("persistentvolumeclaims")
    if not isinstance(pods, list) or not isinstance(pvcs, list):
        raise ValueError("live image or cache provenance is missing")
    images: list[dict[str, str]] = []
    for pod in pods:
        metadata, spec = pod.get("metadata", {}), pod.get("spec", {})
        status = pod.get("status", {})
        for container_type, spec_key, status_key in (("application", "containers", "containerStatuses"), ("init", "initContainers", "initContainerStatuses")):
            statuses = {item.get("name"): item.get("imageID") for item in status.get(status_key, []) if isinstance(item, dict)} if isinstance(status, dict) else {}
            for container in spec.get(spec_key, []) if isinstance(spec, dict) else []:
                if not isinstance(container, dict):
                    continue
                image, image_id = container.get("image"), statuses.get(container.get("name"))
                if not isinstance(image, str) or not isinstance(image_id, str) or not re.search(r"sha256:[0-9a-f]{64}$", image_id):
                    raise ValueError("live workload image digest provenance is missing")
                pinned = re.search(r"@sha256:([0-9a-f]{64})$", image)
                reference_kind = "digest"
                if not pinned:
                    canonical_image = re.sub(r"^registry-1\.docker\.io/", "docker.io/", image)
                    accepted_floating = (_topic24_retained_store(metadata) and
                        {"docker.io/bitnami/postgresql:latest": "postgres", "docker.io/bitnami/valkey:latest": "valkey"}.get(canonical_image)
                        == metadata.get("labels", {}).get("app.kubernetes.io/instance"))
                    version_tag = re.search(r":v?\d[^/@]*$", image)
                    critical_model = any(mount.get("mountPath") == "/models" for mount in container.get("volumeMounts", []))
                    if critical_model or not (accepted_floating or version_tag):
                        raise ValueError("live workload image reference is not an approved version or digest")
                    reference_kind = "accepted-floating-tag" if accepted_floating else "version-tag"
                runtime = re.search(r"sha256:([0-9a-f]{64})$", image_id)
                if pinned and (not runtime or runtime.group(1) != pinned.group(1)):
                    proof_root = (root or Path.cwd()) / "tmp/edai2-gcp/topic24-finalize"
                    candidate = proof_root / "image-platform-provenance" / (hashlib.sha256(image.encode()).hexdigest() + ".json")
                    try:
                        resolved = verify_registry_platform_provenance(candidate, image)
                    except ValueError:
                        resolved = None
                    if not runtime or resolved != "sha256:" + runtime.group(1):
                        raise ValueError("live runtime image digest differs from its pinned registry provenance")
                images.append({"namespace": str(metadata.get("namespace", live_resources.get("namespace", ""))),
                               "pod_uid": str(metadata.get("uid", "")), "container": str(container.get("name", "")),
                               "container_type": container_type, "image": image, "image_id": image_id, "reference_kind": reference_kind})
    if not images:
        raise ValueError("live workload image provenance is empty")
    charts = set()
    for collection_name in TOPIC24_RESOURCE_COLLECTIONS:
        for resource in resources.get(collection_name, []):
            metadata = resource.get("metadata", {})
            labels = metadata.get("labels", {}) if isinstance(metadata, dict) else {}
            release, chart = labels.get("app.kubernetes.io/instance"), labels.get("helm.sh/chart")
            if isinstance(release, str) and isinstance(chart, str):
                charts.add((metadata.get("namespace", live_resources.get("namespace", "")), release, chart))
    if not charts:
        raise ValueError("live Helm chart provenance is empty")
    cache_pvcs = []
    for pvc in pvcs:
        metadata, spec, status = pvc.get("metadata", {}), pvc.get("spec", {}), pvc.get("status", {})
        cache_pvcs.append({"namespace": metadata.get("namespace", live_resources.get("namespace", "")), "name": metadata.get("name"), "uid": metadata.get("uid"), "storage_class": spec.get("storageClassName"), "phase": status.get("phase")})
    root = root or _topic24_root()
    cache_provenance = verify_cache_runtime_provenance(cache_marker, root=root)
    return {"images": sorted(images, key=lambda item: (item["pod_uid"], item["container_type"], item["container"])),
            "charts": [{"namespace": namespace, "release": release, "chart": chart} for namespace, release, chart in sorted(charts)],
            "chart_sources_sha256": hashlib.sha256(_canonical_inventory(_topic24_source_hashes())).hexdigest(),
            "cache_pvcs": sorted(cache_pvcs, key=lambda item: str(item["name"])),
            "model_cache": cache_provenance}


def _topic24_kubectl_runner(kubeconfig: Path, context: str) -> Callable[[list[str]], dict]:
    if not kubeconfig.is_absolute():
        raise ValueError("absolute kubeconfig is required")
    kubeconfig_value, context_value = str(kubeconfig), context

    def runner(command: list[str]) -> dict:
        if not command or command[0] != "kubectl":
            raise ValueError("live runner expects kubectl")
        full = [command[0], "--kubeconfig", kubeconfig_value, "--context", context_value, *command[1:]]
        raw = subprocess.run(full, check=True, capture_output=True, text=True, encoding="utf-8").stdout
        if command[1] == "api-resources":
            return {"items": [line.strip() for line in raw.splitlines() if line.strip()]}
        return json.loads(raw)
    return runner


def build_topic24_inventory(*, kubeconfig: Path, context: str, bindings: dict, runner: Callable[[list[str]], dict] | None = None) -> dict:
    """Collect the five private Service bindings plus sanitized same-target runtime proof."""
    live_runner = runner or _topic24_kubectl_runner(kubeconfig, context)
    endpoints = build_private_endpoint_inventory(bindings, runner=live_runner)["private_endpoints"]
    live_resources = build_live_resource_inventory(runner=live_runner)
    cache_marker = collect_runtime_cache_provenance(live_resources, runner=live_runner)
    return {"provenance": topic24_provenance(kubeconfig, context), "private_endpoints": endpoints,
            "live_resources": live_resources, "workload_provenance": topic24_workload_provenance(live_resources, cache_marker=cache_marker)}


def verify_topic24_inventory(payload: dict, *, kubeconfig: Path, context: str, bindings: dict | None = None,
                             runner: Callable[[list[str]], dict] | None = None, root: Path | None = None) -> None:
    """Validate a fresh, same-target snapshot and its resource-backed provenance."""
    if not isinstance(payload, dict) or set(payload) != {"provenance", "private_endpoints", "live_resources", "workload_provenance"}:
        raise ValueError("Topic 24 inventory provenance or resource proof is incomplete")
    verify_private_endpoint_inventory({"private_endpoints": payload["private_endpoints"]}, list(PRIVATE_ENDPOINT_KEYS))
    live = payload["live_resources"]
    if not isinstance(live, dict) or live.get("namespace") != "edai2" or not isinstance(live.get("resources"), dict):
        raise ValueError("live resource inventory is incomplete")
    resources = live["resources"]
    if live.get("collected_namespaces") != list(TOPIC24_OWNED_NAMESPACES):
        raise ValueError("owned namespace collection is incomplete")
    if set(resources) != set(TOPIC24_RESOURCE_COLLECTIONS) or any(not isinstance(resources[name], list) for name in TOPIC24_RESOURCE_COLLECTIONS):
        raise ValueError("live resource inventory is incomplete")
    if not resources["nodes"] or not (resources["pods"] or resources["deployments"] or resources["statefulsets"] or resources["services"]):
        raise ValueError("live resource proof is empty")
    live_runner = runner or _topic24_kubectl_runner(kubeconfig, context)
    cache_marker = collect_runtime_cache_provenance(live, runner=live_runner)
    if payload["workload_provenance"] != topic24_workload_provenance(live, cache_marker=cache_marker, root=root):
        raise ValueError("image, chart, or cache provenance is stale")
    provenance = payload["provenance"]
    fresh = topic24_provenance(kubeconfig, context)
    if not isinstance(provenance, dict) or set(provenance) != set(fresh):
        raise ValueError("Topic 24 provenance is incomplete")
    if any(provenance.get(key) != fresh.get(key) for key in ("revision", "context", "cluster_fingerprint", "working_tree_sha256", "source_sha256")):
        raise ValueError("Topic 24 provenance does not match the current revision, sources, context, or cluster")
    try:
        captured = datetime.fromisoformat(str(provenance["captured_at_utc"]).replace("Z", "+00:00"))
        age_seconds = (datetime.now(UTC) - captured.astimezone(UTC)).total_seconds()
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Topic 24 provenance timestamp is invalid") from error
    if age_seconds < -300 or age_seconds > 1800:
        raise ValueError("Topic 24 live read-back is stale")
    if _topic24_has_secret_material(payload):
        raise ValueError("Topic 24 inventory carries secret material")
    target_bindings = bindings or load_service_bindings(_topic24_root() / "configs/gke/platform_service_bindings.json")
    live_endpoints = build_private_endpoint_inventory(target_bindings, runner=live_runner)["private_endpoints"]
    if payload["private_endpoints"] != live_endpoints:
        raise ValueError("private Service and EndpointSlice read-back is stale")


def verify_platform_exclusions(payload: dict, forbidden: list[str]) -> None:
    """Prove exclusions from collected Kubernetes resource identities and specs."""
    if not isinstance(payload, dict) or not forbidden:
        raise ValueError("platform resource inventory and forbidden marker contract are required")
    live = payload.get("live_resources")
    if not isinstance(live, dict) or not isinstance(live.get("resources"), dict):
        raise ValueError("platform resource proof is missing")
    resources = live["resources"]
    if set(TOPIC24_RESOURCE_COLLECTIONS) - set(resources) or any(not isinstance(resources.get(name), list) for name in TOPIC24_RESOURCE_COLLECTIONS):
        raise ValueError("platform resource proof is incomplete")
    if not resources["nodes"] or not (resources["pods"] or resources["deployments"] or resources["statefulsets"] or resources["services"]):
        raise ValueError("platform resource proof is empty")
    for service in resources["services"]:
        spec = service.get("spec", {})
        if spec.get("type") == "LoadBalancer" or spec.get("externalIPs"):
            raise ValueError("platform resource inventory contains a forbidden public service")
    forbidden_kinds = {"agent", "tool", "sandboxagent", "appsandboxagent", "remotemcpserver"}
    retained_services = {service["metadata"]["name"] for service in resources["services"]
                         if _topic24_retained_store(service.get("metadata", {}))}
    for collection in resources.values():
        for item in collection:
            kind = str(item.get("kind", "")).replace(".", "").lower()
            if kind in forbidden_kinds:
                raise ValueError("platform resource inventory contains a forbidden agent or tool")
            metadata = item.get("metadata", {})
            labels = metadata.get("labels", {}) if isinstance(metadata, dict) else {}
            release, name = labels.get("app.kubernetes.io/instance"), str(metadata.get("name", "")).lower()
            spec = item.get("spec", {})
            containers = spec.get("containers", []) if isinstance(spec, dict) else []
            template = spec.get("template", {}).get("spec", {}) if isinstance(spec, dict) else {}
            containers += template.get("containers", []) if isinstance(template, dict) else []
            refs = [str(container.get("image", "")).lower() for container in containers if isinstance(container, dict)]
            words = " ".join([name, *refs])
            allowed_broker = release == "airflow" and ("broker" in words or "redis" in words)
            # Substrate brings its own Valkey. It is allowed only in the Substrate namespace.
            allowed_substrate_valkey = (metadata.get("namespace") == "ate-system" and "postgres" not in words and "rustfs" not in words
                and re.fullmatch(r"(?:data-)?valkey-cluster(?:-[a-z0-9-]+)?", name))
            allowed_retained = _topic24_retained_store(metadata) or (kind == "endpointslice" and metadata.get("namespace") == "edai2"
                and labels.get("kubernetes.io/service-name") in retained_services)
            if any(marker in words for marker in ("postgres", "valkey", "rustfs")) and not (allowed_broker or allowed_substrate_valkey or allowed_retained):
                raise ValueError("platform resource inventory contains a forbidden bundled store")


def _require_topic24_target(parser: argparse.ArgumentParser, kubeconfig: str | None, context: str | None) -> None:
    """Require an explicit named kubeconfig context; never the default context."""
    if (kubeconfig is None) != (context is None):
        parser.error("kubeconfig and context are required together")
    if kubeconfig is None or context is None:
        parser.error("kubeconfig and context are required")
    if not context or not Path(kubeconfig).is_file():
        parser.error("kubeconfig must be a readable file with a named context")


def validate_labels(labels: dict[str, str]) -> None:
    if set(labels) - set(STABLE_LABELS) or any(not isinstance(value, str) or not value or len(value) > 128 for value in labels.values()):
        raise ValueError("telemetry label is unknown, unsafe, or high-cardinality")
    if any(_SECRET.search(name) for name in labels):
        raise ValueError("telemetry label contains forbidden PII")


def validate_trace_fixture(spans: list[dict[str, str | None]]) -> None:
    roots = [span["span"] for span in spans if span.get("parent") is None]
    if roots != ["facade"]:
        raise ValueError("trace must contain exactly one facade root")
    if {span.get("span"): span.get("parent") for span in spans} != {span["span"]: span["parent"] for span in TRACE_FIXTURE}:
        raise ValueError("trace parent chain is incomplete or has a new root")


def _validate_log_scopes(alloy: str) -> None:
    """Read the relabel rules. Every log starts as system, and one later rule marks our services as application."""
    code = "\n".join(line for line in alloy.splitlines() if not line.lstrip().startswith("//"))
    rules = [dict(re.findall(r"(?m)^\s*(\w+)\s*=\s*(.+?)\s*$", block)) for block in re.findall(r"rule\s*\{(.*?)\n\s*\}", code, re.DOTALL)]
    scopes = [rule for rule in rules if rule.get("target_label") == '"log_scope"']
    if ([rule.get("replacement") for rule in scopes] != ['"system"', '"application"'] or "source_labels" in scopes[0] or "regex" in scopes[0]
            or "source_labels" not in scopes[1]):
        raise ValueError("log scopes are not separated")
    application = re.compile(scopes[1].get("regex", '""').strip('"'))
    ours = ("coordinator;", "retrieval-agent;", "drift-agent;", "feast-offline-writer;", "feast-online-writer;", ";llmd-primary", ";llmd-comparison")
    if not all(application.fullmatch(name) for name in ours) or any(application.fullmatch(name) for name in (";", "grafana;", ";other", "kagent;kagent")):
        raise ValueError("log scopes are not separated")


def validate_observability_contract(root: Path) -> None:
    """Check the local telemetry fixtures without contacting an observability backend."""
    expected_alerts = {
        "EDAI2ApiToolFailureHigh": {"pending": {"failure_ratio": 0.06}, "firing": {"failure_ratio": 0.06, "for_seconds": 300}},
        "EDAI2RetrievalP95High": {"pending": {"p95_seconds": 0.76}, "firing": {"p95_seconds": 0.76, "for_seconds": 300}},
        "EDAI2MemoryHigh": {"pending": {"usage_ratio": 0.91}, "firing": {"usage_ratio": 0.91, "for_seconds": 300}},
        "EDAI2DiskHigh": {"pending": {"usage_ratio": 0.81}, "firing": {"usage_ratio": 0.81, "for_seconds": 300}},
    }
    if STABLE_LABELS != ("service", "route", "agent", "tool", "model_version", "agent_config", "index_version", "status", "safety_action", "log_scope") or ALERT_FIXTURES != expected_alerts:
        raise ValueError("telemetry fixture contract is invalid")
    validate_trace_fixture(TRACE_FIXTURE)
    prometheus = yaml.safe_load((root / "infra/helm/edai2/values/prometheus.yaml").read_text(encoding="utf-8"))
    alerts = {rule.get("alert") for group in prometheus["serverFiles"]["alerting_rules.yml"]["groups"] for rule in group["rules"]}
    if alerts != set(expected_alerts):
        raise ValueError("alert rules do not match the telemetry fixtures")
    observability = root / "infra/observability"
    generators = yaml.safe_load((observability / "kustomization.yaml").read_text(encoding="utf-8"))["configMapGenerator"]
    dashboards = [observability / name for item in generators if item["name"] == "edai2-grafana-dashboards" for name in item["files"]]
    if ({f"{path.parent.name}/{path.stem}" for path in dashboards} != {"dashboards/http", "dashboards/compute", "dashboards/agents", "dashboards/llm", "dashboards/ab", "lookup/logs", "lookup/traces"}
            or not all(path.is_file() for path in dashboards)):
        raise ValueError("dashboard contract is invalid")
    _validate_log_scopes((observability / "alloy/config.alloy").read_text(encoding="utf-8"))
    for dashboard in dashboards:
        payload = json.loads(dashboard.read_text(encoding="utf-8"))
        for panel in payload.get("panels", []):
            for target in panel.get("targets", []):
                query = target.get("expr", "")
                if "log_scope=~" in query:
                    raise ValueError("dashboard merges log scopes")


def verify_jenkins_evidence(
    payload: dict,
    *,
    expected_commit: str,
    expected_jobs: int,
    require_digest_chain: bool,
    require_wave_order: bool,
) -> dict[str, object]:
    """Fail closed unless existing Jenkins records are immutable and wave-ordered.

    The digest chain covers build, push and deploy: the image tag must pin the
    expected commit, and the remote, pod and expected digests must be identical.
    This proves that no rebuild moved the tag. Wave order is the exact
    ordered partition of job workloads across waves.
    """
    if not isinstance(payload, dict):
        raise ValueError("Jenkins evidence must be a JSON object")
    commit = payload.get("commit_sha")
    jobs = payload.get("jobs")
    waves = payload.get("waves")
    if commit != expected_commit:
        raise ValueError("Jenkins evidence commit mismatch")
    if not isinstance(jobs, list) or len(jobs) != expected_jobs:
        raise ValueError("Jenkins evidence job count mismatch")
    for job in jobs:
        if not isinstance(job, dict) or job.get("commit_sha") != expected_commit:
            raise ValueError("Jenkins evidence commit mismatch")
        if require_digest_chain:
            if job.get("digest_match") is not True:
                raise ValueError("Jenkins evidence digest mismatch")
            remote = job.get("remote_digest")
            pod = job.get("pod_image_digest")
            expected = job.get("expected_digest")
            image = job.get("image")
            if not (isinstance(remote, str) and remote == pod == expected):
                raise ValueError("Jenkins evidence digest chain is broken")
            if not (isinstance(image, str) and image.endswith(":" + expected_commit)):
                raise ValueError("Jenkins evidence image does not pin the commit")
    if require_wave_order:
        if not isinstance(waves, list) or not waves or not all(isinstance(wave, str) and wave for wave in waves):
            raise ValueError("Jenkins evidence waves are invalid")
        ordered = [entry for wave in waves for entry in wave.split(",")]
        workloads = [job.get("workload") for job in jobs]
        if len(ordered) != len(workloads) or len(set(ordered)) != len(ordered):
            raise ValueError("Jenkins evidence wave coverage is invalid")
        if ordered != workloads:
            raise ValueError("Jenkins evidence wave order is violated")
    return {"commit_sha": expected_commit, "jobs": len(jobs)}


def _validate_gke_target(kubeconfig: Path, context: str) -> None:
    if not kubeconfig.is_absolute() or not kubeconfig.is_file():
        raise ValueError("absolute readable kubeconfig is required")
    contexts = {item.get("name") for item in (yaml.safe_load(kubeconfig.read_text(encoding="utf-8")) or {}).get("contexts", []) if isinstance(item, dict)}
    # `edai2-gke` is the dedicated post-rename context written by
    # prepare_private_kube_target/_bind_private_kube_document; raw gcloud
    # contexts keep the gke_{project}_us-central1-a_edai2 form.
    if context not in contexts or (context != "edai2-gke" and not context.startswith("gke_")):
        raise ValueError("exact GKE context is required")


def _validate_tunnel_ttl(value: str) -> None:
    match = re.fullmatch(r"([1-9][0-9]*)(m|h)", value)
    if not match or int(match.group(1)) * (60 if match.group(2) == "h" else 1) > 60:
        raise ValueError("tunnel TTL must be a positive bounded duration")


def build_port_forward_command(kubeconfig: Path, context: str, namespace: str, service: str, local_port: int, service_port: int, address: str = "127.0.0.1") -> list[str]:
    if not kubeconfig.is_absolute() or not context.startswith("gke_") or address != "127.0.0.1" or type(local_port) is not int or not 1024 < local_port <= 65535 or type(service_port) is not int or not 1 <= service_port <= 65535:
        raise ValueError("private tunnels require explicit loopback ports and target")
    return ["kubectl", "--kubeconfig", str(kubeconfig), "--context", context, "-n", namespace, "port-forward", "--address", address, f"service/{service}", f"{local_port}:{service_port}"]


def _cleanup_child(process: object) -> None:
    errors: list[BaseException] = []
    for method, args in (("terminate", ()), ("wait", (5,)), ("poll", ())):
        try:
            outcome = getattr(process, method)(*args)
            if method == "poll" and outcome is None:
                errors.append(RuntimeError("port-forward child leaked"))
        except BaseException as error:
            errors.append(error)
    if errors:
        raise errors[0]


def _remove_runtime(runtime_root: Path) -> None:
    for name in ("stdout.log", "stderr.log", "pid.txt"):
        (runtime_root / name).unlink(missing_ok=True)
    runtime_root.rmdir()


def run_private_capture(*, kubeconfig: Path, context: str, inventory: dict[str, object], inventory_signature: str, key: str, observed: dict[str, object], loopback_only: bool, tunnel_ttl: str, runtime_root: Path, reserve_port: Callable[[], int], process_factory: Callable[..., object], readiness: Callable[[], None], capture_callback: Callable[[dict[str, str]], object], verifier: Callable[[bytes, str], bool] | None = None) -> object:
    _validate_gke_target(kubeconfig, context)
    if not loopback_only:
        raise ValueError("--loopback-only is required")
    _validate_tunnel_ttl(tunnel_ttl)
    expected = validate_private_endpoint(inventory, key, inventory_signature, verifier)
    if observed != expected:
        raise ValueError("private endpoint readback mismatch")
    local_port = reserve_port()
    command = build_port_forward_command(kubeconfig, context, str(expected["namespace"]), str(expected["service_name"]), local_port, int(expected["service_port"]))
    if runtime_root.exists():
        raise ValueError("owned runtime root already exists")
    runtime_root.mkdir(parents=True)
    stdout_path, stderr_path, pid_path = runtime_root / "stdout.log", runtime_root / "stderr.log", runtime_root / "pid.txt"
    process: object | None = None
    try:
        process = process_factory(command, stdout_path, stderr_path)
        start = getattr(process, "start", None)
        if callable(start):
            start()
        pid = getattr(process, "pid", None)
        if type(pid) is not int or pid <= 0:
            raise ValueError("port-forward child has no PID")
        pid_path.write_text(str(pid), encoding="utf-8")
        stdout_path.touch()
        stderr_path.touch()
        readiness()
        return capture_callback({"private_endpoint_key": key, "service_uid": str(expected["service_uid"])})
    finally:
        cleanup_error: BaseException | None = None
        if process is not None:
            try:
                _cleanup_child(process)
            except BaseException as error:
                cleanup_error = error
        _remove_runtime(runtime_root)
        if cleanup_error is not None:
            raise cleanup_error


def _validate_png(path: Path) -> tuple[int, int]:
    if not path.is_file() or path.read_bytes()[:8] != _PNG:
        raise ValueError("PNG signature is invalid")
    with Image.open(path) as image:
        image.verify()
    with Image.open(path) as image:
        image.load()
        if image.format != "PNG" or image.size != (1600, 1000):
            raise ValueError("capture must be a 1600x1000 PNG")
        colors = image.convert("RGB").getcolors(maxcolors=2)
        if image.convert("RGB").getbbox() is None or colors is not None and len(colors) == 1:
            raise ValueError("capture is blank or near-uniform")
        return image.size


def _validate_existing_manifest(manifest_path: Path, root: Path, revision: str, *, workspace: Path | None = None) -> list[dict[str, object]]:
    root = root.resolve()
    if not manifest_path.exists():
        return []
    try:
        entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError("manifest is not valid JSON") from error
    if not isinstance(entries, list) or any(not isinstance(item, dict) or set(item) != set(MANIFEST_FIELDS) for item in entries):
        raise ValueError("manifest schema is invalid")
    if len({item["path"] for item in entries}) != len(entries) or len({item["sha256"] for item in entries}) != len(entries):
        raise ValueError("manifest has duplicate paths or hashes")
    for entry in entries:
        _validate_existing_entry(entry, root, revision, workspace=workspace)
    return entries


def _validate_existing_entry(entry: dict[str, object], root: Path, revision: str, *, workspace: Path | None = None) -> None:
    relative = entry["path"]
    if not isinstance(relative, str) or relative not in REQUIRED_VIEWS:
        raise ValueError("manifest entry is invalid")
    path = (root / relative).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError("manifest entry is invalid")
    if type(entry["width"]) is not int or type(entry["height"]) is not int or (entry["width"], entry["height"]) != (1600, 1000):
        raise ValueError("manifest entry is invalid")
    captured = entry["captured_at_utc"]
    try:
        timestamp = datetime.fromisoformat(captured.replace("Z", "+00:00")) if isinstance(captured, str) else None
    except ValueError as error:
        raise ValueError("manifest entry is invalid") from error
    now = datetime.now(UTC)
    if timestamp is None or timestamp.tzinfo is None or timestamp > now:
        raise ValueError("manifest entry is invalid")
    source = entry["url_or_source"]
    if not isinstance(source, str) or _BAD_PAGE.search(source) or _SECRET.search(source):
        raise ValueError("manifest entry is invalid")
    if relative in LOCAL_RENDER_VIEWS:
        if not (source.startswith("local-render:") or source.startswith("https://")):
            raise ValueError("manifest entry is invalid")
    elif relative in REPORT_VIEWS:
        if not source.startswith("file://"):
            raise ValueError("manifest entry is invalid")
    elif not source.startswith("https://"):
        raise ValueError("manifest entry is invalid")
    if not isinstance(entry["commit_or_revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", entry["commit_or_revision"]):
        raise ValueError("manifest entry is invalid")
    if entry["visible_selectors"] != REQUIRED_VIEWS[relative]:
        raise ValueError("manifest entry is invalid")
    for field in ("visible_selectors", "linked_machine_evidence"):
        value = entry[field]
        if not isinstance(value, list) or not value:
            raise ValueError("manifest entry is invalid")
    workspace = (Path.cwd() if workspace is None else workspace).resolve()
    for linked in entry["linked_machine_evidence"]:
        if not isinstance(linked, dict) or set(linked) != {"path", "sha256"} or not isinstance(linked["path"], str) or not re.fullmatch(r"[0-9a-f]{64}", str(linked["sha256"])):
            raise ValueError("manifest machine evidence is invalid")
        linked_path = Path(linked["path"])
        if linked_path.is_absolute() or ".." in linked_path.parts:
            raise ValueError("manifest machine evidence is invalid")
        machine = (workspace / linked_path).resolve()
        if workspace not in machine.parents or not machine.is_file() or hash_file(machine) != linked["sha256"]:
            raise ValueError("manifest machine evidence hash mismatch")
        try:
            decoded = json.loads(machine.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("manifest machine evidence is invalid") from error
        linked_revision = decoded.get("revision") if isinstance(decoded, dict) else None
        if (
            not isinstance(decoded, dict)
            or _has_secret(decoded)
            or (
                linked_revision is not None
                and (
                    not isinstance(linked_revision, str)
                    or not re.fullmatch(r"[0-9a-f]{40}", linked_revision)
                )
            )
        ):
            raise ValueError("manifest machine evidence is invalid")
        if relative == "terraform_apply.png":
            validate_sanitized_apply_evidence(decoded)
            text = topic22_png_text(path)
            required_text = (
                "EDAI2 Topic 22 Terraform apply evidence", "Result: successful", revision,
                str(decoded.get("plan_sha256", "")), str(linked["sha256"]), "Zone: us-central1-a",
            )
            if not all(value and value in text for value in required_text):
                raise ValueError("manifest Terraform PNG binding is invalid")
    approved_plan_sha = entry["approved_plan_sha256"]
    if approved_plan_sha is not None and (not isinstance(approved_plan_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", approved_plan_sha)):
        raise ValueError("manifest entry is invalid")
    for field in ("proves", "does_not_prove"):
        value = entry[field]
        if not isinstance(value, str) or not value or len(value) > 500 or _SECRET.search(value):
            raise ValueError("manifest entry is invalid")
    digest = entry["sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("manifest entry is invalid")
    _validate_png(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("manifest entry is invalid")


def record_rendered_capture(*, final_path: Path, root: Path, writer: Callable[[Path], None], source: str, revision: str, visible_selectors: list[str], machine_evidence: list[str], proves: str, does_not_prove: str, manifest_path: Path, workspace: Path | None = None, replace: Callable[[Path, Path], None] = os.replace) -> dict[str, object]:
    """Record a locally rendered executed-result view; source is its file URL."""
    if not source.startswith("file://"):
        raise ValueError("rendered capture source must be a file URL")
    if Path(final_path).name not in REPORT_VIEWS:
        raise ValueError("rendered capture is limited to executed-result views")
    return record_capture(
        final_path=final_path, root=root, writer=writer, source=source, revision=revision,
        visible_selectors=visible_selectors, machine_evidence=machine_evidence,
        proves=proves, does_not_prove=does_not_prove, manifest_path=manifest_path,
        workspace=workspace, replace=replace,
    )


def record_capture(*, final_path: Path, root: Path, writer: Callable[[Path], None], source: str, revision: str, visible_selectors: list[str], machine_evidence: list[str], proves: str, does_not_prove: str, manifest_path: Path, workspace: Path | None = None, replace: Callable[[Path, Path], None] = os.replace) -> dict[str, object]:
    root, final_path, manifest_path = root.resolve(), final_path.resolve(), manifest_path.resolve()
    workspace = (Path.cwd() if workspace is None else workspace).resolve()
    expected = REQUIRED_VIEWS.get(final_path.name)
    local_render = final_path.name in LOCAL_RENDER_VIEWS and source.startswith("local-render:")
    if local_render:
        safe_source = not _BAD_PAGE.search(source) and not _SECRET.search(source)
    elif final_path.name in REPORT_VIEWS:
        safe_source = source.startswith("file://") and not _BAD_PAGE.search(source) and not _SECRET.search(source)
    else:
        safe_source = source.startswith("https://") and not _BAD_PAGE.search(source) and not _SECRET.search(source)
    safe_lists = visible_selectors == expected and all(isinstance(item, str) and item for item in machine_evidence)
    if root not in final_path.parents or root not in manifest_path.parents or expected is None or not safe_source or not re.fullmatch(r"[0-9a-f]{40}", revision) or not safe_lists or not machine_evidence or not proves or not does_not_prove or len(proves) > 500 or len(does_not_prove) > 500 or _SECRET.search(proves + does_not_prove):
        raise ValueError("capture metadata is unsafe or incomplete")
    temporary, manifest_temp = final_path.with_name(f".{final_path.stem}.tmp.png"), manifest_path.with_name(f".{manifest_path.name}.tmp")
    rollback_png, rollback_manifest = final_path.with_name(f".{final_path.name}.rollback"), manifest_path.with_name(f".{manifest_path.name}.rollback")
    previous_final, previous_manifest = (final_path.read_bytes() if final_path.exists() else None), (manifest_path.read_bytes() if manifest_path.exists() else None)
    try:
        writer(temporary)
        width, height = _validate_png(temporary)
        digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
        linked = []
        approved_plan_sha: str | None = None
        for value in machine_evidence:
            machine = Path(value).resolve()
            if not machine.is_file():
                raise ValueError("linked machine evidence is missing")
            try:
                relative_machine = machine.relative_to(workspace).as_posix()
            except ValueError as error:
                raise ValueError("linked machine evidence is outside the workspace") from error
            linked.append({"path": relative_machine, "sha256": hash_file(machine)})
            decoded = json.loads(machine.read_text(encoding="utf-8"))
            if not isinstance(decoded, dict) or _has_secret(decoded):
                raise ValueError("linked machine evidence is unsafe")
            if final_path.name == "terraform_apply.png":
                candidate = decoded.get("plan_sha256")
                if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-f]{64}", candidate):
                    raise ValueError("linked machine evidence lacks an approved plan hash")
                approved_plan_sha = candidate
        entry = {"path": final_path.relative_to(root).as_posix(), "width": width, "height": height, "captured_at_utc": datetime.now(UTC).isoformat(), "url_or_source": source, "commit_or_revision": revision, "visible_selectors": visible_selectors, "linked_machine_evidence": linked, "approved_plan_sha256": approved_plan_sha, "sha256": digest, "proves": proves, "does_not_prove": does_not_prove}
        existing = _validate_existing_manifest(manifest_path, root, revision, workspace=workspace)
        if any(item["path"] == entry["path"] or item["sha256"] == digest for item in existing):
            raise ValueError("duplicate capture hash")
        manifest_temp.write_text(json.dumps([*existing, entry], indent=2) + "\n", encoding="utf-8")
        try:
            replace(temporary, final_path)
            replace(manifest_temp, manifest_path)
        except BaseException:
            if previous_final is None:
                final_path.unlink(missing_ok=True)
            else:
                rollback_png.write_bytes(previous_final); replace(rollback_png, final_path)
            if previous_manifest is None:
                manifest_path.unlink(missing_ok=True)
            else:
                rollback_manifest.write_bytes(previous_manifest); replace(rollback_manifest, manifest_path)
            raise
        return entry
    finally:
        for path in (temporary, manifest_temp, rollback_png, rollback_manifest):
            path.unlink(missing_ok=True)


def _revision() -> str:
    revision = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("revision is invalid")
    return revision


def _browser_writer_with_state(url: str, selectors: list[str], storage_state: Path) -> Callable[[Path], None]:
    def writer(destination: Path) -> None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(viewport={"width": 1600, "height": 1000}, storage_state=str(storage_state))
            page = context.new_page()
            try:
                page.goto(url, wait_until="networkidle", timeout=60_000)
                visible_text = page.locator("body").inner_text(timeout=10_000)
                if _BAD_PAGE.search(visible_text) or _SECRET.search(visible_text) or re.search(r"\b\d{4,}[- ]\d{4,}[- ]\d{4,}\b", visible_text):
                    raise ValueError("authenticated billing page is unsafe")
                if any(selector.lower() not in visible_text.lower() for selector in selectors):
                    raise ValueError("required billing selectors are not visible")
                page.screenshot(path=str(destination), full_page=False)
            finally:
                context.close()
                browser.close()
    return writer


def _anonymous_page_factory():
    from playwright.sync_api import sync_playwright

    manager = sync_playwright().start()
    browser = manager.chromium.launch()
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    page._topic26_resources = (context, browser, manager)  # type: ignore[attr-defined]
    return page


def _live_login_page(page: object, body: str) -> bool:
    """Detect a real login form without rejecting anonymous 'Sign in' links."""

    url = str(getattr(page, "url", "")).lower()
    if any(path in url for path in ("/login", "/auth/sign-in", "/auth/sign-up")):
        return True
    if "Email or username" in body and "Password" in body:
        return True
    if "Sign in to Jenkins" in body:
        return True
    return "Create new account" in body and "Password" in body


def _tunnel_page_writer(
    url: str, selectors: list[str], page_factory: Callable[[], object] | None = None,
    secret_pattern: re.Pattern[str] | None = None, *, redact_pii: bool = False,
) -> Callable[[Path], None]:
    """Capture one tunneled private UI after asserting required selectors."""
    factory = page_factory or _anonymous_page_factory
    forbidden = secret_pattern or _SECRET

    def writer(destination: Path) -> None:
        page = factory()
        resources = getattr(page, "_topic27_resources", ()) or getattr(page, "_topic26_resources", ())
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
            if hasattr(page, "wait_for_timeout"):
                page.wait_for_timeout(10000)
            if redact_pii and hasattr(page, "evaluate"):
                page.evaluate(
                    "() => { document.body.innerHTML = document.body.innerHTML"
                    ".replace(/[\\w.+-]+@[\\w.-]+\\.[a-z]{2,}/gi, '[redacted]'); }"
                )
            body = page.locator("body").inner_text(timeout=10_000)
            if _live_login_page(page, body) or forbidden.search(body) or re.search(r"\b\d{4,}[- ]\d{4,}[- ]\d{4,}\b", body):
                raise ValueError("tunneled page is unsafe")
            missing = [selector for selector in selectors if selector.lower() not in body.lower()]
            if missing:
                raise ValueError(f"required selectors not visible: {missing}")
            page.screenshot(path=str(destination), full_page=False)
        finally:
            for resource in resources:
                resource.close() if hasattr(resource, "close") else resource.stop()

    return writer


def _capture_png_bytes(writer: Callable[[Path], None]) -> bytes:
    with tempfile.TemporaryDirectory(prefix="topic26-capture-") as tmp:
        path = Path(tmp) / "capture.png"
        writer(path)
        return path.read_bytes()


def verify_topic26_screenshots(
    manifest_path: Path, root: Path, names: list[str], revision: str | None = None, workspace: Path | None = None
) -> None:
    """Verify exactly the two Topic 26 owned screenshots against the manifest."""
    allowed = {"agentregistry_agents.png", "keda_scale.png"}
    if not names or set(names) - allowed:
        raise ValueError("Topic 26 screenshot set is invalid")
    entries = _validate_existing_manifest(manifest_path, root, revision or _manifest_revision(manifest_path), workspace=workspace)
    actual = {entry["path"] for entry in entries}
    if not set(names).issubset(actual):
        raise ValueError("Topic 26 screenshot is missing")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _route_hosts(manifest_path: Path) -> dict[str, str]:
    """Read route hosts from an ingress route manifest (YAML multi-doc)."""
    try:
        documents = [item for item in yaml.safe_load_all(manifest_path.read_text(encoding="utf-8")) if item]
    except (OSError, yaml.YAMLError) as error:
        raise ValueError("route manifest is invalid") from error
    hosts: dict[str, str] = {}
    for document in documents:
        try:
            host = document["spec"]["rules"][0]["host"]
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError("route manifest is invalid") from error
        if not isinstance(host, str) or "." not in host:
            raise ValueError("route manifest is invalid")
        hosts[host.split(".")[0]] = host
    if not hosts:
        raise ValueError("route manifest is invalid")
    return hosts


def _ui_set_machine_files(machine_root: Path, names: list[str]) -> dict[str, list[Path]]:
    """Resolve machine evidence per UI name; optional A-B files attach when present."""
    telemetry = machine_root / "observability/telemetry.json"
    live = machine_root / "observability/topic27_live.json"
    rate_limit = machine_root / "gateway/https_rate_limit.json"
    agent_ab = machine_root / "evaluation/agent_ab.json"
    model_ab = machine_root / "evaluation/model_ab.json"
    primary = telemetry if telemetry.is_file() else live
    if not primary.is_file() or not rate_limit.is_file():
        raise ValueError("UI set machine evidence is missing")
    files: dict[str, list[Path]] = {}
    for name in names:
        if name == "chat_auth_rate_limit":
            files[name] = [rate_limit]
        elif name == "grafana_ab" and agent_ab.is_file() and model_ab.is_file():
            files[name] = [primary, agent_ab, model_ab]
        else:
            files[name] = [primary]
    return files


def _authenticated_page_factory(storage_state: Path, *, basic_auth: bool = False) -> object:
    from playwright.sync_api import sync_playwright

    if not storage_state.is_file():
        raise ValueError("browser storage state is missing")
    manager = sync_playwright().start()
    browser = manager.chromium.launch()
    credential = os.environ.get("EDAI2_BASIC_AUTH", "")
    credentials = None
    if ":" in credential:
        username, password = credential.split(":", 1)
        credentials = {"username": username, "password": password}
    context = browser.new_context(
        viewport={"width": 1600, "height": 1000},
        storage_state=str(storage_state),
        http_credentials=credentials,
    )
    page = context.new_page()
    page._topic27_resources = (context, browser, manager)  # type: ignore[attr-defined]
    return page


def _parse_named_urls(value: str) -> dict[str, str]:
    """Parse name=url pairs; URLs stay explicit so no address is ever guessed."""
    pairs = [item.split("=", 1) for item in value.split(",") if item] if value else []
    if not pairs or any(len(pair) != 2 or not pair[0] or not pair[1] for pair in pairs):
        raise ValueError("named URLs are invalid")
    urls = dict(pairs)
    if len(urls) != len(pairs):
        raise ValueError("named URLs are invalid")
    return urls


def capture_ui_set(
    *,
    names: list[str],
    urls: dict[str, str],
    machine_files: dict[str, list[Path]],
    screenshots_dir: Path,
    manifest_path: Path,
    revision: str,
    page_factory: Callable[[], object],
    page_factory_for_name: Callable[[str], object] | None = None,
    workspace: Path | None = None,
) -> list[dict[str, object]]:
    """Capture one named UI set; every URL is explicit and host-checked by the caller."""
    expected = UI_SETS["gateway-observability"]
    if len(names) != len(expected) or set(names) != set(expected):
        raise ValueError("UI set names must be exactly the gateway-observability set")
    if set(urls) != set(names) or any(not url.startswith("https://") for url in urls.values()):
        raise ValueError("UI set URL map is invalid")
    if set(machine_files) != set(names) or any(not files for files in machine_files.values()):
        raise ValueError("UI set machine evidence is invalid")
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for name in names:
        filename = name + ".png"
        route, proves, does_not_prove = UI_SET_SPECS[name]
        host = urls[name].split("://", 1)[1].split("/", 1)[0]
        if host.split(".")[0] != route:
            raise ValueError(f"UI set URL host does not match route {route}")
        entries.append(record_capture(
            final_path=screenshots_dir / filename, root=screenshots_dir,
            writer=_tunnel_page_writer(urls[name], LIVE_VIEW_CHECKS.get(filename, REQUIRED_VIEWS[filename]), page_factory_for_name(name) if page_factory_for_name else page_factory, _TELEMETRY_SECRET, redact_pii=True),
            source=urls[name], revision=revision, visible_selectors=REQUIRED_VIEWS[filename],
            machine_evidence=[str(path) for path in machine_files[name]],
            proves=proves, does_not_prove=does_not_prove,
            manifest_path=manifest_path, workspace=workspace,
        ))
    return entries


def capture_jenkins_six_pages(
    *,
    jobs_path: Path,
    urls: dict[str, str],
    screenshots_dir: Path,
    manifest_path: Path,
    revision: str,
    page_factory: Callable[[], object],
    workspace: Path | None = None,
    fetch_urls: dict[str, str] | None = None,
) -> list[dict[str, object]]:
    """Capture six Jenkins pages in one browser session without rebuilding.

    The single page object is created once and reused; any replay/rebuild URL
    fails closed, and job identities must match the verified machine record.
    Recorded URLs use the https loopback form of the Topic 26 tunnel precedent;
    fetch_urls optionally names the plaintext loopback fetch address.
    """
    if set(urls) != set(JENKINS_PAGES):
        raise ValueError("Jenkins URL map must name exactly the six owned pages")
    for url in urls.values():
        lowered = url.lower()
        if not url.startswith("https://") or "replay" in lowered or "rebuild" in lowered or "buildnow" in lowered:
            raise ValueError("Jenkins rebuild action is forbidden")
    try:
        payload = json.loads(jobs_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Jenkins machine evidence is invalid") from error
    known = {job.get("job") for job in payload.get("jobs", [])} if isinstance(payload, dict) else set()
    if any(JENKINS_PAGES[name] not in known for name in JENKINS_PAGES):
        raise ValueError("Jenkins job identity is not in the verified record")
    for name, url in urls.items():
        if JENKINS_PAGES[name] not in url:
            raise ValueError("Jenkins URL does not address its verified job")
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    fetch = fetch_urls or {}
    entries = []
    for name in JENKINS_PAGES:
        filename = name + ".png"
        job = JENKINS_PAGES[name]
        entries.append(record_capture(
            final_path=screenshots_dir / filename, root=screenshots_dir,
            writer=_tunnel_page_writer(fetch.get(name, urls[name]), LIVE_VIEW_CHECKS.get(filename, REQUIRED_VIEWS[filename]), page_factory, _JENKINS_PAGE_SECRET, redact_pii=True),
            source=urls[name], revision=revision, visible_selectors=REQUIRED_VIEWS[filename],
            machine_evidence=[str(jobs_path)],
            proves=f"Jenkins {job} build page shows SUCCESS at the common commit.",
            does_not_prove="It does not prove a rebuild; no build was triggered.",
            manifest_path=manifest_path, workspace=workspace,
        ))
    return entries


def _render_report_html(
    title: str, rows: list[tuple[str, str]], selectors: list[str] | None = None
) -> str:
    """Render one executed-result table; every cell is escaped, nothing executes."""
    import html as _html

    cells = "".join(
        f"<tr><th>{_html.escape(key)}</th><td>{_html.escape(value)}</td></tr>" for key, value in rows
    )
    contract = "".join(f"<li>{_html.escape(item)}</li>" for item in (selectors or []))
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{_html.escape(title)}</title></head>"
        f"<body><h1>{_html.escape(title)}</h1><table>{cells}</table>"
        f"<section><h2>Evidence contract</h2><ul>{contract}</ul></section></body></html>"
    )


REPORT_PROVES = {
    "coverage_and_api_fixtures": ("Coverage report with totals and suite identity is visible.", "It does not prove mutation quality."),
    "ep_bva": ("Boundary partition report with passing totals is visible.", "It does not prove production behavior."),
    "mutation": ("Mutation score with classified status counts is visible.", "It does not prove coverage."),
    "properties_crosshair": ("Property and bounded CrossHair report is visible.", "It does not prove exhaustive verification."),
    "locust_report": ("Locust totals, p95, and run duration are visible.", "It does not prove production load shape."),
}


def capture_report_view(
    *,
    name: str,
    html_title: str,
    rows: list[tuple[str, str]],
    machine_files: list[Path],
    screenshots_dir: Path,
    manifest_path: Path,
    revision: str,
    page_factory: Callable[[], object],
    workspace: Path | None = None,
) -> dict[str, object]:
    """Screenshot one rendered executed-result report and link its machine JSON."""
    filename = name + ".png"
    if filename not in REPORT_VIEWS or filename not in REQUIRED_VIEWS:
        raise ValueError("report view is unknown")
    if not rows or not machine_files:
        raise ValueError("report view needs rows and machine evidence")
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    html_path = screenshots_dir / f".{name}.report.html"
    html_path.write_text(
        _render_report_html(html_title, rows, REQUIRED_VIEWS[filename]), encoding="utf-8"
    )
    proves, does_not_prove = REPORT_PROVES[name]
    return record_rendered_capture(
        final_path=screenshots_dir / filename, root=screenshots_dir,
        writer=_tunnel_page_writer(html_path.as_uri(), REQUIRED_VIEWS[filename], page_factory, _TELEMETRY_SECRET),
        source=html_path.as_uri(), revision=revision, visible_selectors=REQUIRED_VIEWS[filename],
        machine_evidence=[str(path) for path in machine_files],
        proves=proves, does_not_prove=does_not_prove,
        manifest_path=manifest_path, workspace=workspace,
    )


def capture_agent_chats(
    *,
    agents: list[str],
    urls: dict[str, str],
    chat_post: Callable[[str, str], dict],
    registry_path: Path,
    notebooks: dict[str, Path],
    https_evidence: Path,
    chat_evidence_path: Path,
    screenshots_dir: Path,
    manifest_path: Path,
    revision: str,
    page_factory: Callable[[], object],
    workspace: Path | None = None,
) -> list[dict[str, object]]:
    """Chat each agent once over the routed endpoint, then capture its live chat view.

    Transcripts enter a machine evidence JSON; screenshots show the live chat UI,
    so every required selector must be genuinely visible — never rendered in.
    """
    expected = ["retrieval", "drift", "coordinator"]
    if list(agents) != expected:
        raise ValueError("agent chats must cover retrieval, drift, and coordinator")
    if set(urls) != set(agents) or any(not url.startswith("https://") for url in urls.values()):
        raise ValueError("agent chat URL map is invalid")
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("agent registry evidence is invalid") from error
    if not isinstance(registry, dict):
        raise ValueError("agent registry evidence is invalid")
    for agent in agents:
        notebook = notebooks.get(agent)
        if agent in ("retrieval", "drift") and (notebook is None or not notebook.is_file()):
            raise ValueError(f"agent notebook evidence is missing: {agent}")
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    transcripts: dict[str, dict] = {}
    for agent in agents:
        transcript = chat_post(agent, f"Hello {agent}, summarize order status with citations.")
        if not isinstance(transcript, dict):
            raise ValueError(f"agent chat response is invalid: {agent}")
        for field in ("version", "request", "route", "tool", "answer"):
            if not transcript.get(field):
                raise ValueError(f"agent chat transcript is incomplete: {agent}")
        transcripts[agent] = {"agent": agent, **transcript}
    chat_evidence_path.parent.mkdir(parents=True, exist_ok=True)
    chat_evidence_path.write_text(json.dumps(transcripts, sort_keys=True) + "\n", encoding="utf-8")
    entries = []
    for agent in agents:
        filename = f"kagent_{agent}_chat.png"
        linked = [str(registry_path), str(https_evidence), str(chat_evidence_path)]
        notebook = notebooks.get(agent)
        if notebook is not None and notebook.is_file():
            linked.append(str(notebook))
        entries.append(record_capture(
            final_path=screenshots_dir / filename, root=screenshots_dir,
            writer=_tunnel_page_writer(urls[agent], REQUIRED_VIEWS[filename], page_factory, _TELEMETRY_SECRET),
            source=urls[agent], revision=revision, visible_selectors=REQUIRED_VIEWS[filename],
            machine_evidence=linked,
            proves=f"Named {agent} agent with version, request, routing result, and grounded output is visible.",
            does_not_prove="It does not prove multi-turn conversation.",
            manifest_path=manifest_path, workspace=workspace,
        ))
    return entries


def collect_property_crosshair(
    *,
    hypothesis_target: str,
    crosshair_targets: list[str],
    per_condition_timeout: int,
    per_path_timeout: int,
    runner: Callable[[list[str], int], dict],
    seed: int = 0,
) -> dict[str, object]:
    """Run Hypothesis and bounded CrossHair; timeouts are recorded, never passed."""
    if not hypothesis_target or not crosshair_targets:
        raise ValueError("property collection needs a hypothesis target and CrossHair targets")
    if per_condition_timeout <= 0 or per_path_timeout <= 0:
        raise ValueError("CrossHair timeouts must be positive")
    hypothesis = runner(
        [sys.executable, "-m", "pytest", hypothesis_target, "-q", f"--hypothesis-seed={seed}"],
        600,
    )
    crosshair: dict[str, dict] = {}
    overall = hypothesis.get("exit_code") == 0
    for target in crosshair_targets:
        try:
            outcome = runner(
                [sys.executable, "-m", "crosshair", "check",
                 f"--per_condition_timeout={per_condition_timeout}",
                 f"--per_path_timeout={per_path_timeout}", target],
                per_condition_timeout + per_path_timeout + 60,
            )
        except TimeoutError:
            crosshair[target] = {"status": "timeout", "counterexample": None, "output_tail": "runner timeout"}
            overall = False
            continue
        status = "pass" if outcome.get("exit_code") == 0 else "fail"
        if status != "pass":
            overall = False
        crosshair[target] = {
            "status": status, "exit_code": outcome.get("exit_code"),
            "counterexample": outcome.get("output", "") if status != "pass" else None,
            "output_tail": str(outcome.get("output", ""))[-500:],
        }
    return {
        "hypothesis": {"target": hypothesis_target, "seed": seed, **hypothesis},
        "crosshair": crosshair,
        "per_condition_timeout": per_condition_timeout, "per_path_timeout": per_path_timeout,
        "passed": overall,
    }


def verify_screenshot_topic(
    manifest_path: Path, root: Path, topic: int, expected_count: int,
    revision: str | None = None, workspace: Path | None = None,
) -> dict[str, object]:
    """Verify a topic owns exactly its named screenshots at the expected count.

    Per-entry dimensions, SHA-256, URLs, revision, selectors, and machine links
    are validated by the manifest check; here the owned set must match exactly,
    so a duplicate, renamed, or missing file fails closed.
    """
    owned = TOPIC_SCREENSHOT_SETS.get(topic)
    if owned is None:
        raise ValueError("screenshot topic is unknown")
    entries = _validate_existing_manifest(
        manifest_path, root, revision or _manifest_revision(manifest_path), workspace=workspace
    )
    actual = [entry["path"] for entry in entries if entry["path"] in owned]
    if len(actual) != expected_count or set(actual) != set(owned):
        if len(actual) != expected_count:
            raise ValueError("screenshot topic count mismatch")
        raise ValueError("screenshot topic owned entry is missing")
    return {"topic": topic, "count": len(actual)}


PENDING_PRODUCER_IMAGES = ("design_patterns.png", "whole_course_diagram.png")
PENDING_PRODUCER_TOPIC = "32"
DEFAULT_UI_DIMENSIONS = (1600, 1000)
DEFAULT_SECTION03_DIMENSIONS = (1600, 900)
DEFAULT_EXTRA = ("gcp_billing_spend.png",)


def _parse_dimensions(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)x(\d+)", value.strip()) if isinstance(value, str) else None
    if not match:
        raise ValueError("dimensions must look like WxH")
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        raise ValueError("dimensions must be positive")
    return (width, height)


def _flatten_expected_extra(values: list[str] | str | None) -> list[str]:
    if values is None:
        return list(DEFAULT_EXTRA)
    items: list[str] = []
    raw = values if isinstance(values, list) else [values]
    for entry in raw:
        for part in str(entry).split(","):
            name = part.strip()
            if name:
                items.append(name)
    seen: set[str] = set()
    unique: list[str] = []
    for name in items:
        if name not in seen:
            seen.add(name)
            unique.append(name)
    return unique


def _audit_png(path: Path, expected: tuple[int, int]) -> tuple[int, int, str]:
    try:
        size_bytes = path.stat().st_size
    except OSError as error:
        raise ValueError(f"byte-check failed: {error}") from error
    if size_bytes <= 0:
        raise ValueError("empty file")
    try:
        prefix = path.read_bytes()[:8]
    except OSError as error:
        raise ValueError(f"byte-check failed: {error}") from error
    if prefix != _PNG:
        raise ValueError("png-signature-invalid")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image.load()
            actual = (int(image.size[0]), int(image.size[1]))
    except Exception as error:
        raise ValueError(f"decode-failed: {type(error).__name__}") from error
    if actual != (int(expected[0]), int(expected[1])):
        raise ValueError(f"dimension-mismatch: got {actual[0]}x{actual[1]} expected {expected[0]}x{expected[1]}")
    return (*actual, hashlib.sha256(path.read_bytes()).hexdigest())


def verify_screenshots_only(
    *,
    root: Path | str | None = None,
    manifest: Path | str | None = None,
    section03_manifest: Path | str | None = None,
    expected_edai2_count: int | None = None,
    expected_extra: list[str] | str | None = None,
    ui_dimensions: tuple[int, int] | str | None = None,
    section03_dimensions: tuple[int, int] | str | None = None,
    output: Path | str | None = None,
    strict_partial: bool = False,
    allow_pending_producer_topic: str | int | None = None,
    workspace: Path | str | None = None,
) -> dict[str, object]:
    """Read-only T31 screenshot audit; never writes/replaces PNGs or manifests."""
    ui_expected = _parse_dimensions(ui_dimensions) if isinstance(ui_dimensions, str) else (tuple(ui_dimensions) if ui_dimensions is not None else DEFAULT_UI_DIMENSIONS)
    s03_expected = _parse_dimensions(section03_dimensions) if isinstance(section03_dimensions, str) else (tuple(section03_dimensions) if section03_dimensions is not None else DEFAULT_SECTION03_DIMENSIONS)
    if len(ui_expected) != 2 or any(type(v) is not int or v <= 0 for v in ui_expected):
        raise ValueError("ui dimensions are invalid")
    if len(s03_expected) != 2 or any(type(v) is not int or v <= 0 for v in s03_expected):
        raise ValueError("section03 dimensions are invalid")
    extras = _flatten_expected_extra(expected_extra)
    for name in extras:
        if not name or "/" in name or "\\" in name or ".." in name or name not in REQUIRED_VIEWS:
            raise ValueError(f"expected extra is invalid: {name}")
    pending_topic: str | None = None
    if allow_pending_producer_topic is not None:
        pending_topic = str(allow_pending_producer_topic).strip()
        if pending_topic != PENDING_PRODUCER_TOPIC:
            raise ValueError("only topic 32 may be a pending producer")
    pending_allowed = bool(strict_partial or pending_topic == PENDING_PRODUCER_TOPIC)
    edai2_names = sorted(set(REQUIRED_VIEWS) - set(extras))
    if expected_edai2_count is not None:
        if type(expected_edai2_count) is not int or expected_edai2_count < 0:
            raise ValueError("expected edai2 count is invalid")
        if len(edai2_names) != expected_edai2_count:
            raise ValueError(f"expected-edai2-count mismatch: inventory has {len(edai2_names)} edai2 names plus {len(extras)} extra")
    root_path = Path(root) if root is not None else None
    manifest_path = Path(manifest) if manifest is not None else None
    if manifest_path is None and root_path is not None:
        candidate = root_path / "screenshots"
        base = candidate if candidate.is_dir() else root_path
        manifest_path = base / "ui_manifest.json"
    if manifest_path is not None:
        screenshots_dir = manifest_path.parent
    elif root_path is not None:
        candidate = root_path / "screenshots"
        screenshots_dir = candidate if candidate.is_dir() else root_path
    else:
        raise ValueError("audit needs --root or --manifest")
    workspace_path = Path(workspace).resolve() if workspace is not None else Path.cwd().resolve()
    manifest_by_path: dict[str, dict] = {}
    if manifest_path is not None and manifest_path.exists():
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("ui manifest is not valid JSON") from error
        if not isinstance(payload, list):
            raise ValueError("ui manifest schema is invalid")
        for entry in payload:
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                manifest_by_path[entry["path"]] = entry
    output_path = Path(output) if output is not None else None
    if output_path is not None and manifest_path is not None:
        try:
            if output_path.resolve() == manifest_path.resolve():
                raise ValueError("audit output must not overwrite the manifest")
        except OSError:
            pass
        try:
            if screenshots_dir.resolve() in output_path.resolve().parents:
                raise ValueError("audit output must not land inside the screenshots dir")
        except OSError:
            pass
    files: list[dict[str, object]] = []
    for name in sorted(set(edai2_names) | set(extras)):
        kind = "extra" if name in extras else "edai2"
        target = screenshots_dir / name
        manifest_entry = manifest_by_path.get(name)
        manifest_sha = manifest_entry.get("sha256") if isinstance(manifest_entry, dict) else None
        if not target.is_file():
            if name in PENDING_PRODUCER_IMAGES and pending_allowed:
                files.append({"name": name, "path": str(target), "kind": kind, "status": "PendingProducer",
                              "reason": "producer-topic-32-not-yet-produced", "width": None, "height": None,
                              "sha256": None, "manifest_sha256": manifest_sha})
            else:
                files.append({"name": name, "path": str(target), "kind": kind, "status": "Missing",
                              "reason": "not-found", "width": None, "height": None,
                              "sha256": None, "manifest_sha256": manifest_sha})
            continue
        try:
            width, height, digest = _audit_png(target, (int(ui_expected[0]), int(ui_expected[1])))
        except ValueError as error:
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": str(error), "width": None, "height": None,
                          "sha256": None, "manifest_sha256": manifest_sha})
            continue
        if manifest_entry is None:
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": "manifest-entry-missing", "width": width, "height": height,
                          "sha256": digest, "manifest_sha256": None})
            continue
        if not isinstance(manifest_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_sha):
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": "manifest-sha-invalid", "width": width, "height": height,
                          "sha256": digest, "manifest_sha256": manifest_sha})
            continue
        if digest != manifest_sha:
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": "hash-mismatch", "width": width, "height": height,
                          "sha256": digest, "manifest_sha256": manifest_sha})
            continue
        entry_width, entry_height = manifest_entry.get("width"), manifest_entry.get("height")
        if entry_width is not None and entry_height is not None and (entry_width, entry_height) != (width, height):
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": "manifest-dimension-mismatch", "width": width, "height": height,
                          "sha256": digest, "manifest_sha256": manifest_sha})
            continue
        linked = manifest_entry.get("linked_machine_evidence")
        if not isinstance(linked, list) or not linked:
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": "machine-link-missing", "width": width, "height": height,
                          "sha256": digest, "manifest_sha256": manifest_sha})
            continue
        link_error: str | None = None
        for item in linked:
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                link_error = "machine-link-invalid"
                break
            rel = Path(str(item["path"]))
            if rel.is_absolute() or ".." in rel.parts:
                link_error = "machine-link-invalid"
                break
            machine = (workspace_path / rel).resolve()
            try:
                inside = workspace_path in machine.parents
            except OSError:
                inside = False
            if not inside or not machine.is_file():
                link_error = f"machine-link-missing: {item['path']}"
                break
            expected_link_sha = item.get("sha256")
            if isinstance(expected_link_sha, str) and re.fullmatch(r"[0-9a-f]{64}", expected_link_sha):
                try:
                    actual_link_sha = hashlib.sha256(machine.read_bytes()).hexdigest()
                except OSError:
                    link_error = f"machine-link-unreadable: {item['path']}"
                    break
                if actual_link_sha != expected_link_sha:
                    link_error = f"machine-link-hash-mismatch: {item['path']}"
                    break
        if link_error is not None:
            files.append({"name": name, "path": str(target), "kind": kind, "status": "Fail",
                          "reason": link_error, "width": width, "height": height,
                          "sha256": digest, "manifest_sha256": manifest_sha})
            continue
        files.append({"name": name, "path": str(target), "kind": kind, "status": "Pass",
                      "reason": None, "width": width, "height": height,
                      "sha256": digest, "manifest_sha256": manifest_sha})
    if section03_manifest is not None:
        s03_manifest_path = Path(section03_manifest)
        try:
            s03_payload = json.loads(s03_manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("section03 manifest is not valid JSON") from error
        evidence = None
        if isinstance(s03_payload, dict):
            artifacts = s03_payload.get("artifacts")
            if isinstance(artifacts, dict) and isinstance(artifacts.get("evidence_image"), dict):
                evidence = artifacts["evidence_image"]
            elif isinstance(s03_payload.get("evidence_image"), dict):
                evidence = s03_payload["evidence_image"]
        if not isinstance(evidence, dict) or not isinstance(evidence.get("path"), str) or not isinstance(evidence.get("sha256"), str):
            raise ValueError("section03 manifest evidence image is invalid")
        rel = Path(str(evidence["path"]))
        image_path = (s03_manifest_path.parent / rel) if not rel.is_absolute() else rel
        expected_s03_sha = str(evidence["sha256"])
        if not re.fullmatch(r"[0-9a-f]{64}", expected_s03_sha):
            raise ValueError("section03 manifest sha is invalid")
        if not image_path.is_file():
            files.append({"name": image_path.name, "path": str(image_path), "kind": "section03",
                          "status": "Missing", "reason": "not-found", "width": None, "height": None,
                          "sha256": None, "manifest_sha256": expected_s03_sha})
        else:
            try:
                width, height, digest = _audit_png(image_path, (int(s03_expected[0]), int(s03_expected[1])))
            except ValueError as error:
                files.append({"name": image_path.name, "path": str(image_path), "kind": "section03",
                              "status": "Fail", "reason": str(error), "width": None, "height": None,
                              "sha256": None, "manifest_sha256": expected_s03_sha})
            else:
                if digest != expected_s03_sha:
                    files.append({"name": image_path.name, "path": str(image_path), "kind": "section03",
                                  "status": "Fail", "reason": "hash-mismatch", "width": width, "height": height,
                                  "sha256": digest, "manifest_sha256": expected_s03_sha})
                else:
                    files.append({"name": image_path.name, "path": str(image_path), "kind": "section03",
                                  "status": "Pass", "reason": None, "width": width, "height": height,
                                  "sha256": digest, "manifest_sha256": expected_s03_sha})
    summary = {"pass": sum(1 for f in files if f["status"] == "Pass"),
               "fail": sum(1 for f in files if f["status"] == "Fail"),
               "missing": sum(1 for f in files if f["status"] == "Missing"),
               "pending_producer": sum(1 for f in files if f["status"] == "PendingProducer"),
               "total": len(files)}
    result: dict[str, object] = {
        "mode": "verify-screenshots-only",
        "root": str(root_path) if root_path is not None else None,
        "screenshots_dir": str(screenshots_dir),
        "manifest": str(manifest_path) if manifest_path is not None else None,
        "section03_manifest": str(section03_manifest) if section03_manifest is not None else None,
        "expected_edai2_count": expected_edai2_count,
        "expected_extra": extras,
        "ui_dimensions": [int(ui_expected[0]), int(ui_expected[1])],
        "section03_dimensions": [int(s03_expected[0]), int(s03_expected[1])],
        "strict_partial": bool(strict_partial),
        "allow_pending_producer_topic": pending_topic,
        "files": files,
        "summary": summary,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


_RECAPTURE_REACHABILITY_KINDS = frozenset({
    "private-loopback-tunnel", "public-temp-route", "local-render", "browser-console",
})


def _normalize_reachability(value: object) -> str:
    text = str(value).strip().lower().replace("_", "-").replace(" ", "-")
    while "--" in text:
        text = text.replace("--", "-")
    return text


def merge_review(audit: dict, reviews: list) -> dict:
    """Merge machine audit with human visual reviews; pure local check, no cluster calls.

    Machine and visual must agree for ``accept``; any disagreement rejects the
    file. Reviewer identity, visual result, and reason are recorded per file.
    """
    if not isinstance(audit, dict):
        raise ValueError("audit must be an object")
    if not isinstance(reviews, list):
        raise ValueError("reviews must be a list")
    by_path: dict[str, dict] = {}
    for review in reviews:
        if not isinstance(review, dict) or not isinstance(review.get("path"), str):
            raise ValueError("review entry must carry a path")
        by_path[review["path"]] = review
    merged: dict[str, dict] = {}
    for path in sorted(set(audit) | set(by_path)):
        entry = audit.get(path)
        machine_pass = isinstance(entry, dict) and str(entry.get("status", "")).strip().lower() == "pass"
        review = by_path.get(path)
        reviewer = review.get("reviewer") if isinstance(review, dict) else None
        reason = review.get("reason") if isinstance(review, dict) else None
        visual = str(review.get("result", "")).strip().lower() if isinstance(review, dict) else "missing"
        decision = "accept" if (machine_pass and visual == "pass") else "reject"
        merged[path] = {
            "machine": "pass" if machine_pass else "fail",
            "visual": visual,
            "reviewer": reviewer,
            "reason": reason,
            "decision": decision,
        }
    return merged


def recapture(paths: list, policy: dict | None = None) -> dict:
    """Dispatch recapture requests; pure local function, never touches files or cluster.

    Each image needs an explicit per-image reachability record (private-loopback
    tunnel, public temp route, local-render, or browser-console) in ``policy``;
    anything missing or unrecognized defers as ``deferred-no-policy``. A valid
    record only marks the image ``deferred-operator-recapture`` -- this function
    performs no capture and never overwrites a valid file.
    """
    if not isinstance(paths, list):
        raise ValueError("paths must be a list")
    table = policy if isinstance(policy, dict) else {}
    result: dict[str, str] = {}
    for path in paths:
        if not isinstance(path, str) or not path:
            raise ValueError("recapture path must be a nonempty string")
        record = table.get(path)
        kind: str | None = None
        if isinstance(record, dict):
            for key in ("reachability", "kind", "route"):
                if isinstance(record.get(key), str):
                    kind = _normalize_reachability(record[key])
                    break
        elif isinstance(record, str):
            kind = _normalize_reachability(record)
        result[path] = "deferred-operator-recapture" if kind in _RECAPTURE_REACHABILITY_KINDS else "deferred-no-policy"
    return result


_RUN_MANIFEST_SLICE_LIMIT = 1_000_000
_RUN_MANIFEST_PLAN_FILES = {
    "22": "evidence/04_2_llm_design/completion/22-gcp-account-budget-terraform-apply.md",
    "23": "evidence/04_2_llm_design/completion/23-vault-kms-model-cache-bootstrap.md",
    "24": "evidence/04_2_llm_design/completion/24-compact-platform-install.md",
    "25": "evidence/04_2_llm_design/completion/25-jenkins-six-workload-deploy.md",
    "26": "evidence/04_2_llm_design/completion/26-keda-agent-ha-registry-rollbacks.md",
    "27": "evidence/04_2_llm_design/completion/27-observability-https-jenkins-evidence.md",
    "28": "evidence/04_2_llm_design/completion/28-rag-inference-benchmarks.md",
    "29": "evidence/04_2_llm_design/completion/29-evaluation-ab-notebooks-load-test-evidence.md",
    "30": "evidence/04_2_llm_design/completion/30-persistence-vault-recovery-resume.md",
    "31": "evidence/04_2_llm_design/completion/31-final-screenshot-qa-teardown.md",
    "32": "evidence/04_2_llm_design/completion/32-topic32-producer-images.md",
}


def _run_manifest_rel(path: Path, workspace: Path) -> str:
    try:
        return path.resolve().relative_to(workspace.resolve()).as_posix()
    except (OSError, ValueError):
        return path.as_posix()


def _run_manifest_meta(path: Path, workspace: Path) -> dict[str, object]:
    rel = _run_manifest_rel(path, workspace)
    try:
        size = path.stat().st_size
    except OSError:
        return {"path": rel, "status": "Missing", "reason": "not-found"}
    if size > _RUN_MANIFEST_SLICE_LIMIT:
        return {
            "path": rel, "status": "Missing",
            "reason": f"source-exceeds-single-slice ({size} bytes); remainder in {rel}#bytes-{_RUN_MANIFEST_SLICE_LIMIT}:",
            "remainder": f"{rel}#bytes-{_RUN_MANIFEST_SLICE_LIMIT}:",
            "size_bytes": size,
        }
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        return {"path": rel, "status": "Missing", "reason": f"unreadable: {error}", "size_bytes": size}
    return {"path": rel, "status": "Present", "sha256": digest, "size_bytes": size}


def _run_manifest_json(path: Path, workspace: Path) -> tuple[dict[str, object] | list | None, dict[str, object]]:
    meta = _run_manifest_meta(path, workspace)
    if meta.get("status") != "Present":
        return None, meta
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        rel = _run_manifest_rel(path, workspace)
        return None, {"path": rel, "status": "Missing", "reason": f"invalid-json: {error}"}
    return payload, meta


def build_run_manifest(
    *,
    root: Path | str,
    allow_pending_producer_topic: str | int | None = None,
    strict_partial: bool = False,
    output: Path | str,
    workspace: Path | str | None = None,
    revision: str | None = None,
) -> dict[str, object]:
    """Fail-closed T31 strict-partial run manifest; read-only except --output."""
    if strict_partial is not True:
        raise ValueError("run manifest requires --strict-partial")
    if str(allow_pending_producer_topic or "").strip() != PENDING_PRODUCER_TOPIC:
        raise ValueError("only topic 32 may be a pending producer")
    if root is None or output is None:
        raise ValueError("run manifest requires --root and --output")
    workspace_path = Path(workspace).resolve() if workspace is not None else Path.cwd().resolve()
    root_path = Path(root)
    if not root_path.is_absolute():
        root_path = (workspace_path / root_path).resolve()
    else:
        root_path = root_path.resolve()
    output_path = Path(output)
    if not output_path.is_absolute():
        output_path = (Path.cwd().resolve() / output_path).resolve()
    else:
        output_path = output_path.resolve()
    try:
        current_revision = revision or _revision()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise ValueError(f"run manifest revision is unavailable: {error}") from error
    if not re.fullmatch(r"[0-9a-f]{40}", current_revision):
        raise ValueError("run manifest revision is invalid")
    root_rel = _run_manifest_rel(root_path, workspace_path)
    cost_path = root_path / "gke" / "cost_forecast_topic31.json"
    capacity_path = root_path / "gke" / "platform_capacity.json"
    preflight_path = root_path / "gke" / "gcp_preflight_topic31.json"
    jobs_path = root_path / "cicd" / "jobs.json"
    fingerprint_path = root_path / "gke" / "persistence_before.json"
    ledger_path = root_path / "gke" / "usage_ledger.json"
    backend_path = workspace_path / "tmp" / "edai2-gcp" / "terraform-data" / "topic22-backend-initialized-proof.json"
    screenshots_manifest = root_path / "screenshots" / "ui_manifest.json"
    section03_manifest = workspace_path / "evidence" / "03_data_generator_improvement" / "section03_manifest.json"
    if not section03_manifest.is_file():
        section03_manifest = None
    cost_payload, cost_meta = _run_manifest_json(cost_path, workspace_path)
    if isinstance(cost_payload, dict):
        cost_section: dict[str, object] = {
            **cost_meta, "status": "Present",
            "budget_amount_vnd": cost_payload.get("budget_amount_vnd"),
            "current_spend_vnd": cost_payload.get("current_spend_vnd"),
            "console_spend_vnd": cost_payload.get("console_spend_vnd"),
            "operator_spend_vnd": cost_payload.get("current_spend_vnd"),
            "operator_spend_source": _run_manifest_rel(cost_path, workspace_path),
            "forecast_vnd": cost_payload.get("forecast_vnd"),
            "forecast_ceiling_vnd": cost_payload.get("forecast_ceiling_vnd"),
            "requested_ttl_hours": cost_payload.get("requested_ttl_hours"),
            "trial_remaining_hours": cost_payload.get("trial_remaining_hours"),
            "trial_credit_vnd": cost_payload.get("trial_credit_vnd"),
            "ok": cost_payload.get("ok"),
        }
        if cost_payload.get("ok") is not True:
            cost_section["status"] = "Partial"
            cost_section["reason"] = "forecast gate is not ok"
    else:
        cost_section = {**cost_meta, "status": "Missing", "reason": str(cost_meta.get("reason", "not-found"))}
    ledger_payload, ledger_meta = _run_manifest_json(ledger_path, workspace_path)
    cost_section["usage_ledger"] = ledger_meta
    capacity_payload, capacity_meta = _run_manifest_json(capacity_path, workspace_path)
    if isinstance(capacity_payload, dict):
        capacity_section: dict[str, object] = {
            **capacity_meta, "status": "Present",
            "profile": capacity_payload.get("profile"),
            "ttl_hours": capacity_payload.get("ttl_hours"),
            "resources": capacity_payload.get("resources"),
        }
    else:
        capacity_section = {**capacity_meta, "status": "Missing", "reason": str(capacity_meta.get("reason", "not-found"))}
    ttl_section: dict[str, object] = {
        "path": str(cost_section.get("path")),
        "status": cost_section.get("status"),
        "requested_ttl_hours": cost_section.get("requested_ttl_hours"),
        "trial_remaining_hours": cost_section.get("trial_remaining_hours"),
        "capacity_ttl_hours": capacity_section.get("ttl_hours"),
    }
    if ttl_section["status"] != "Present":
        ttl_section["reason"] = str(cost_section.get("reason", "cost forecast unavailable"))
    _, preflight_meta = _run_manifest_json(preflight_path, workspace_path)
    cost_section["preflight"] = preflight_meta
    backend_payload, backend_meta = _run_manifest_json(backend_path, workspace_path)
    if isinstance(backend_payload, dict) and isinstance(backend_payload.get("revision"), str):
        backend_section: dict[str, object] = {
            **backend_meta, "status": "Present",
            "revision": backend_payload.get("revision"),
            "observed_at_utc": backend_payload.get("observed_at_utc"),
            "ok": backend_payload.get("ok"),
        }
    else:
        reason = str(backend_meta.get("reason", "not-found"))
        if backend_meta.get("status") == "Present":
            reason = "backend proof revision is invalid"
        backend_section = {**backend_meta, "status": "Missing", "reason": reason}
    jobs_payload, jobs_meta = _run_manifest_json(jobs_path, workspace_path)
    if isinstance(jobs_payload, dict) and isinstance(jobs_payload.get("jobs"), list):
        jobs = jobs_payload["jobs"]
        matched = sum(1 for job in jobs if isinstance(job, dict) and job.get("digest_match") is True)
        commit = jobs_payload.get("commit_sha")
        jobs_section: dict[str, object] = {
            **jobs_meta, "status": "Present" if (len(jobs) == 6 and matched == 6) else "Partial",
            "expected_jobs": 6, "found_jobs": len(jobs),
            "digest_match_count": matched,
            "commit_sha": commit,
            "ci_commit_noted": commit,
        }
        if jobs_section["status"] != "Present":
            jobs_section["reason"] = f"expected 6 digest matches, found {matched}/{len(jobs)}"
    else:
        jobs_section = {**jobs_meta, "status": "Missing", "reason": str(jobs_meta.get("reason", "not-found"))}
    audit = verify_screenshots_only(
        root=root_path, manifest=screenshots_manifest,
        section03_manifest=section03_manifest,
        expected_edai2_count=30, expected_extra=["gcp_billing_spend.png"],
        ui_dimensions=(1600, 1000), section03_dimensions=(1600, 900),
        output=None, strict_partial=True,
        allow_pending_producer_topic="32", workspace=workspace_path,
    )
    summary = audit.get("summary") if isinstance(audit.get("summary"), dict) else {}
    files = audit.get("files") if isinstance(audit.get("files"), list) else []
    pending = sorted(str(item.get("name")) for item in files if isinstance(item, dict) and item.get("status") == "PendingProducer")
    missing = sorted(str(item.get("name")) for item in files if isinstance(item, dict) and item.get("status") == "Missing")
    screenshot_section: dict[str, object] = {
        "status": "Partial",
        "reason": "strict-partial: 2 pending-producer (topic 32), remainder missing except section03 pass; visual QA deferred",
        "summary": summary,
        "pending": pending,
        "missing": missing,
        "manifest": _run_manifest_rel(screenshots_manifest, workspace_path),
        "section03_manifest": _run_manifest_rel(section03_manifest, workspace_path) if section03_manifest is not None else None,
        "screenshots_dir": _run_manifest_rel(screenshots_manifest.parent, workspace_path),
    }
    if pending != sorted(PENDING_PRODUCER_IMAGES):
        screenshot_section["status"] = "Partial"
        screenshot_section["reason"] = f"pending-producer scope drifted: {pending}"
    fp_payload, fp_meta = _run_manifest_json(fingerprint_path, workspace_path)
    if isinstance(fp_payload, dict) and isinstance(fp_payload.get("subsystems"), dict):
        subsystems = fp_payload["subsystems"]
        deferred = sorted(name for name, item in subsystems.items() if isinstance(item, dict) and item.get("status") == "deferred")
        fingerprint_section: dict[str, object] = {
            **fp_meta, "status": "Partial" if deferred else "Present",
            "captured_at": fp_payload.get("captured_at"),
            "revision": fp_payload.get("revision"),
            "deferred": deferred,
            "deferred_count": len(deferred),
        }
        if deferred:
            fingerprint_section["reason"] = f"{len(deferred)} subsystems deferred with pending owning-topic accessor contract"
    else:
        fingerprint_section = {**fp_meta, "status": "Missing", "reason": str(fp_meta.get("reason", "not-found"))}
    completions: dict[str, object] = {}
    for topic in ("22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32"):
        rel = _RUN_MANIFEST_PLAN_FILES.get(topic)
        if rel is None:
            completions[topic] = {"path": f"evidence/04_2_llm_design/completion/{topic}-*.md", "status": "Missing", "reason": "producer-topic-32-not-yet-produced" if topic == "32" else "no plan file mapped"}
            continue
        plan_path = workspace_path / rel
        plan_rel = _run_manifest_rel(plan_path, workspace_path)
        try:
            size = plan_path.stat().st_size
        except OSError:
            reason = "producer-topic-32-not-yet-produced" if topic == "32" else "not-found"
            completions[topic] = {"path": plan_rel, "status": "Missing", "reason": reason}
            continue
        if size > _RUN_MANIFEST_SLICE_LIMIT:
            completions[topic] = {
                "path": plan_rel, "status": "Missing",
                "reason": f"source-exceeds-single-slice ({size} bytes); remainder in {plan_rel}#bytes-{_RUN_MANIFEST_SLICE_LIMIT}:",
                "remainder": f"{plan_rel}#bytes-{_RUN_MANIFEST_SLICE_LIMIT}:",
                "size_bytes": size,
            }
            continue
        try:
            text = plan_path.read_text(encoding="utf-8")
        except OSError as error:
            completions[topic] = {"path": plan_rel, "status": "Missing", "reason": f"unreadable: {error}"}
            continue
        if "## Completion" in text:
            completions[topic] = {"path": plan_rel, "status": "Present", "sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(), "size_bytes": size}
        else:
            completions[topic] = {"path": plan_rel, "status": "Missing", "reason": "completion-record-absent"}
    visual_path = workspace_path / "evidence/04_2_llm_design/screenshots/topic31_visual_review.json"
    visual_section: dict[str, object]
    if visual_path.is_file():
        try:
            visual_payload = json.loads(visual_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            visual_payload = {}
        visual_section = {
            "path": _run_manifest_rel(visual_path, workspace_path),
            "sha256": hashlib.sha256(visual_path.read_bytes()).hexdigest(),
            "status": visual_payload.get("status", "unknown"),
            "reviewer": visual_payload.get("reviewer"),
            "method": visual_payload.get("method"),
            "human_eyes": visual_payload.get("human_eyes"),
            "inspected_count": visual_payload.get("inspected_count", 0),
        }
    else:
        visual_section = {
            "status": "deferred-to-operator",
            "reason": "no screenshots visually inspected; original-resolution inspection deferred to operator",
            "inspected_count": 0,
        }
    exceptions_path = workspace_path / "evidence/04_2_llm_design/gke/topic31-approved-exceptions.json"
    exceptions_section: dict[str, object] = {}
    if exceptions_path.is_file():
        try:
            exceptions_section = json.loads(exceptions_path.read_text(encoding="utf-8"))
            exceptions_section["path"] = _run_manifest_rel(exceptions_path, workspace_path)
            exceptions_section["sha256"] = hashlib.sha256(exceptions_path.read_bytes()).hexdigest()
        except (OSError, json.JSONDecodeError):
            exceptions_section = {"status": "unreadable"}
    teardown_path = workspace_path / "evidence/04_2_llm_design/gke/teardown.json"
    teardown_section: dict[str, object] = {"status": "absent"}
    if teardown_path.is_file():
        try:
            teardown_payload = json.loads(teardown_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            teardown_payload = {}
        teardown_section = {
            "path": _run_manifest_rel(teardown_path, workspace_path),
            "sha256": hashlib.sha256(teardown_path.read_bytes()).hexdigest(),
            "ok": teardown_payload.get("ok", False),
            "proof": teardown_payload.get("proof", {}),
            "counts": teardown_payload.get("counts", {}),
        }
    screenshot_summary = screenshot_section.get("summary", {}) if isinstance(screenshot_section, dict) else {}
    summary_ok = (
        screenshot_summary.get("fail") == 0
        and screenshot_summary.get("pending_producer") == 0
        and visual_section.get("status") == "pass"
        and teardown_section.get("ok") is True
        and bool(exceptions_section)
    )
    summary_status = "Completed-with-approved-exceptions" if summary_ok else "Partial"
    summary_reason = (
        f"strict-partial run: {screenshot_summary.get('fail', '?')} fail, "
        f"{screenshot_summary.get('missing', '?')} missing, "
        f"{screenshot_summary.get('pending_producer', '?')} pending_producer; "
        f"approved exceptions in T22/T26/T27/T28/T29; "
        f"visual QA agent-delegated ({visual_section.get('inspected_count', 0)} images); "
        f"teardown ok={teardown_section.get('ok', False)}"
    )
    manifest: dict[str, object] = {
        "mode": "run-manifest-strict-partial",
        "strict_partial": True,
        "allow_pending_producer_topic": "32",
        "root": root_rel,
        "revision": current_revision,
        "cost": cost_section,
        "capacity": capacity_section,
        "ttl": ttl_section,
        "backend_proof": backend_section,
        "jobs": jobs_section,
        "screenshot_audit": screenshot_section,
        "fingerprint": fingerprint_section,
        "completion_records": completions,
        "approved_exceptions": exceptions_section,
        "teardown": teardown_section,
        "visual_qa": visual_section,
        "summary": {
            "status": summary_status,
            "reason": summary_reason,
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    temporary = output_path.with_name(f".{output_path.name}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, output_path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return manifest


def run_topic26_capture(
    *,
    capture: str,
    kubeconfig: Path,
    context: str,
    inventory: dict,
    inventory_signature: str,
    tunnel_ttl: str,
    local_port: int,
    viewport: str,
    output: Path,
    manifest: Path,
    machine_evidence: Path,
    revision: str,
    page_factory: Callable[[], object],
    process_factory: Callable[..., object],
    reserve_port: Callable[[], int],
    readiness: Callable[[], None],
    workspace: Path | None = None,
) -> dict[str, object]:
    """Tunnel to the private endpoint, screenshot it, and link machine evidence."""
    spec = TOPIC26_CAPTURES.get(capture)
    if spec is None:
        raise ValueError("unknown Topic 26 capture")
    if viewport != "1600x1000":
        raise ValueError("Topic 26 viewport must be 1600x1000")
    if Path(output).name != spec["filename"]:
        raise ValueError("Topic 26 output filename mismatch")
    try:
        payload = json.loads(Path(machine_evidence).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("machine evidence is invalid") from error
    if not isinstance(payload, dict) or _has_secret(payload):
        raise ValueError("machine evidence is unsafe")
    observed = validate_private_endpoint(inventory, spec["endpoint_key"], inventory_signature)
    url = f"https://127.0.0.1:{local_port}/{spec['endpoint_key']}"
    writer = _tunnel_page_writer(url, REQUIRED_VIEWS[spec["filename"]], page_factory)
    png = run_private_capture(
        kubeconfig=kubeconfig, context=context, inventory=inventory, inventory_signature=inventory_signature,
        key=spec["endpoint_key"], observed=observed, loopback_only=True, tunnel_ttl=tunnel_ttl,
        runtime_root=Path(manifest).parent / ".topic26-tunnel", reserve_port=reserve_port,
        process_factory=process_factory, readiness=readiness,
        capture_callback=lambda _info: _capture_png_bytes(writer),
    )
    if not isinstance(png, bytes):
        raise ValueError("capture callback must return PNG bytes")
    return record_capture(
        final_path=Path(output), root=Path(manifest).parent,
        writer=lambda destination: destination.write_bytes(png),
        source=url, revision=revision, visible_selectors=REQUIRED_VIEWS[spec["filename"]],
        machine_evidence=[str(machine_evidence)], proves=spec["proves"], does_not_prove=spec["does_not_prove"],
        manifest_path=Path(manifest), workspace=workspace,
    )


def _subprocess_process_factory(command: list[str], stdout_path: Path, stderr_path: Path) -> object:
    """Spawn a port-forward child whose stdio is owned by the runtime root."""
    stdout_handle = open(stdout_path, "wb")  # noqa: PTH123
    try:
        stderr_handle = open(stderr_path, "wb")  # noqa: PTH123
    except BaseException:
        stdout_handle.close()
        raise
    try:
        process = subprocess.Popen(command, stdout=stdout_handle, stderr=stderr_handle)
    except BaseException:
        stdout_handle.close()
        stderr_handle.close()
        raise
    stdout_handle.close()
    stderr_handle.close()
    return process


def _ephemeral_port() -> int:
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _tcp_readiness(port: int, timeout_s: int = 60) -> Callable[[], None]:
    def wait_ready() -> None:
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=2):
                    return
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"port {port} never became ready") from None
                time.sleep(1)

    return wait_ready


def _playwright_page_factory(storage_state: Path):
    from playwright.sync_api import sync_playwright

    manager = sync_playwright().start()
    browser = manager.chromium.launch()
    context = browser.new_context(viewport={"width": 1600, "height": 1000}, storage_state=str(storage_state))
    page = context.new_page()
    page._topic22_resources = (context, browser, manager)  # type: ignore[attr-defined]
    return page


def _billing_page_writer(
    url: str,
    storage_state: Path,
    *,
    project_alias_sha256: str,
    operator_project: str = "",
    raw_identifiers: tuple[str, ...] = (),
    observed_at: str,
    required_markers: list[str],
    pii_selectors: list[str],
    page_factory: Callable[[Path], object] = _playwright_page_factory,
) -> Callable[[Path], None]:
    """Capture an authenticated real Console page after masking PII and adding a sanitized observation banner."""
    required_markers, pii_selectors = validate_billing_selectors(required_markers, pii_selectors)
    if not re.fullmatch(r"[0-9a-f]{64}", project_alias_sha256) or not required_markers or not pii_selectors:
        raise ValueError("billing capture contract is incomplete")
    _parse_capture_time(observed_at)

    def writer(destination: Path) -> None:
        page = page_factory(storage_state)
        resources = getattr(page, "_topic22_resources", ())
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
            if not str(page.url).startswith("https://console.cloud.google.com/billing"):
                raise ValueError("billing page redirected outside Billing Console")
            for marker in required_markers:
                page.wait_for_selector(marker, state="visible", timeout=10_000)
            body = page.locator("body").inner_text(timeout=10_000)
            if _BAD_PAGE.search(body):
                raise ValueError("authenticated billing page is not ready")
            for selector in pii_selectors:
                locator = page.locator(selector)
                if locator.count() < 1:
                    raise ValueError("required billing PII mask target is absent")
                locator.evaluate_all("nodes => nodes.forEach(node => { node.textContent = '[REDACTED]'; node.style.filter = 'blur(8px)'; })")
            post_mask = page.locator("body").inner_text(timeout=10_000)
            if (operator_project and operator_project in post_mask) or any(value and value in post_mask for value in raw_identifiers):
                raise ValueError("billing page redaction is incomplete")
            annotation = {"project_alias_sha256": project_alias_sha256, "observed_at_utc": observed_at}
            page.evaluate("annotation => { const banner=document.createElement('div'); banner.id='edai2-sanitized-observation'; banner.textContent=`EDAI2 sanitized observation | project alias ${annotation.project_alias_sha256} | observed ${annotation.observed_at_utc}`; Object.assign(banner.style,{position:'fixed',top:'0',left:'0',right:'0',zIndex:'2147483647',background:'#0b3558',color:'white',padding:'12px',font:'16px sans-serif'}); document.body.appendChild(banner); }", annotation)
            page.screenshot(path=str(destination), full_page=False)
        finally:
            for resource in resources:
                resource.close() if hasattr(resource, "close") else resource.stop()
    return writer


def billing_writer_from_operator(
    operator: dict[str, object],
    *,
    page_factory: Callable[[Path], object] = _playwright_page_factory,
) -> Callable[[Path], None]:
    """Construct the browser writer solely from an already validated private bundle."""
    resolved = operator.get("resolved_paths")
    if not isinstance(resolved, dict) or not isinstance(resolved.get("browser_storage_state"), Path):
        raise ValueError("private browser state is absent")
    project, url, observed = operator.get("project_id"), operator.get("billing_console_url"), operator.get("spend_observed_at")
    if not all(isinstance(value, str) and value for value in (project, url, observed)):
        raise ValueError("billing operator input is invalid")
    return _billing_page_writer(
        url, resolved["browser_storage_state"],
        project_alias_sha256=hashlib.sha256(project.encode()).hexdigest(),
        operator_project=project,
        raw_identifiers=tuple(str(operator.get(key, "")) for key in ("project_id", "billing_account_id", "recovery_sink", "budget_notification_target")),
        observed_at=observed,
        required_markers=operator.get("billing_required_markers"),
        pii_selectors=operator.get("billing_pii_selectors"),
        page_factory=page_factory,
    )


def _parse_capture_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("billing observation timestamp must include timezone")
    return parsed


def validate_private_browser_state(value: str | Path, workspace: Path) -> Path:
    path, root = Path(value).resolve(), (workspace / "tmp" / "edai2-gcp").resolve()
    if root not in path.parents or not path.is_file() or path.suffix.lower() != ".json":
        raise ValueError("private browser state is invalid")
    return path


class Topic22InventoryAdapter(Protocol):
    def read(self, operator_inputs: Path) -> dict[str, object]: ...


def _resolve_executable(name: str, environment: dict[str, str]) -> str:
    """Resolve a bare binary name against the given environment, mirroring check_budget._run_gcloud_private.

    On Windows an extensionless ``.CMD`` name (e.g. ``gcloud``) is unresolvable
    under an explicit environment, so the absolute path must be used.
    """
    return shutil.which(name, path=environment.get("PATH")) or name


class GcloudRestTopic22InventoryAdapter:
    """Production read-only inventory boundary; the private bundle supplies all identifiers off-argv."""

    def __init__(
        self,
        *,
        workspace: Path | None = None,
        operator_loader: Callable[[Path, Path], dict[str, object]] | None = None,
        runner: Callable[[list[str], dict[str, str]], str] | None = None,
        token_supplier: Callable[[], str] | None = None,
        requester: Callable[[str, str, dict[str, str], dict[str, object] | None], dict[str, object]] | None = None,
    ) -> None:
        self._workspace = (Path.cwd() if workspace is None else workspace).resolve()
        if operator_loader is None:
            operator_loader = load_topic22_operator_inputs
        self._operator_loader = operator_loader
        self._runner = runner or self._run
        self._token_supplier = token_supplier
        if requester is None:
            requester = topic22_rest_request
        self._requester = requester

    @staticmethod
    def _run(command: list[str], environment: dict[str, str]) -> str:
        executable = _resolve_executable(command[0], environment)
        return subprocess.run([executable, *command[1:]], check=True, capture_output=True, text=True, encoding="utf-8", env=environment).stdout

    def _json_command(self, command: list[str], environment: dict[str, str]) -> object:
        raw = self._runner(command, environment)
        try:
            return json.loads(raw)
        finally:
            raw = ""

    def read(self, operator_inputs: Path) -> dict[str, object]:
        operator = self._operator_loader(operator_inputs, self._workspace)
        if not isinstance(operator, dict) or not isinstance(operator.get("resolved_paths"), dict):
            raise ValueError("private inventory input is invalid")
        paths = operator["resolved_paths"]
        project, billing = operator.get("project_id"), operator.get("billing_account_id")
        if not all(isinstance(value, str) and value for value in (project, billing)):
            raise ValueError("private inventory identifiers are invalid")
        environment = dict(os.environ)
        environment.update({
            "TF_DATA_DIR": str(paths["tf_data_dir"]),
            "CLOUDSDK_CONFIG": str(paths["gcloud_config_dir"]),
            "GOOGLE_APPLICATION_CREDENTIALS": str(paths["application_default_credentials"]),
        })
        outputs = self._json_command(["terraform", "-chdir=infra/terraform/edai2", "output", "-json"], environment)
        if not isinstance(outputs, dict):
            raise ValueError("Terraform output readback is invalid")

        def output(name: str) -> object:
            entry = outputs.get(name)
            if not isinstance(entry, dict) or "value" not in entry:
                raise ValueError(f"Terraform output is missing: {name}")
            return entry["value"]

        bucket_name, kms_key, wi_outputs = output("bucket_name"), output("kms_key_id"), output("workload_identity_bindings")
        if not all(isinstance(value, str) and value for value in (bucket_name, kms_key)) or not isinstance(wi_outputs, dict):
            raise ValueError("Terraform foundation outputs are invalid")
        backend_text = Path(paths["terraform_backend_config"]).read_text(encoding="utf-8")
        backend_values = dict(re.findall(r'^\s*(bucket|prefix)\s*=\s*"([^"\r\n]+)"\s*$', backend_text, flags=re.MULTILINE))
        if set(backend_values) != {"bucket", "prefix"}:
            raise ValueError("Terraform backend readback is invalid")

        token = self._token_supplier() if self._token_supplier is not None else self._runner(["gcloud", "auth", "print-access-token"], environment).strip()
        if not token:
            raise ValueError("inventory access token is empty")

        def rest(method: str, url: str, body: dict[str, object] | None = None) -> dict[str, object]:
            result = self._requester(method, url, {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, body)
            if not isinstance(result, dict):
                raise ValueError("inventory REST response is invalid")
            return result

        def paged(url: str, item_key: str) -> list[dict[str, object]]:
            """Read bounded REST pages and reject cycles before a partial inventory can pass."""
            token: str | None = None
            seen: set[str] = set()
            results: list[dict[str, object]] = []
            for _ in range(20):
                suffix = "" if token is None else ("&" if "?" in url else "?") + urlencode({"pageToken": token})
                payload = rest("GET", url + suffix)
                values = payload.get(item_key, [])
                if not isinstance(values, list) or any(not isinstance(item, dict) for item in values):
                    raise ValueError("paged inventory REST response is invalid")
                results.extend(values)
                next_token = payload.get("nextPageToken")
                if next_token is None:
                    return results
                if not isinstance(next_token, str) or not next_token or next_token in seen:
                    raise ValueError("paged inventory REST response is invalid")
                seen.add(next_token)
                token = next_token
            raise ValueError("paged inventory REST response is invalid")

        try:
            encoded_project = quote(project, safe="")
            project_payload = rest("GET", f"https://cloudresourcemanager.googleapis.com/v3/projects/{encoded_project}")
            project_number = resource_manager_project_number(project_payload, project)
            cluster = rest("GET", f"https://container.googleapis.com/v1/projects/{encoded_project}/zones/us-central1-a/clusters/edai2")
            pools_payload = rest("GET", f"https://container.googleapis.com/v1/projects/{encoded_project}/zones/us-central1-a/clusters/edai2/nodePools")
            repositories = paged(f"https://artifactregistry.googleapis.com/v1/projects/{encoded_project}/locations/us-central1/repositories", "repositories")
            encoded_bucket = quote(bucket_name, safe="")
            bucket = rest("GET", f"https://storage.googleapis.com/storage/v1/b/{encoded_bucket}")
            bucket_iam = rest("GET", f"https://storage.googleapis.com/storage/v1/b/{encoded_bucket}/iam")
            storage_service_account = rest("GET", f"https://storage.googleapis.com/storage/v1/projects/{encoded_project}/serviceAccount")
            encoded_key = quote(kms_key, safe="/")
            kms = rest("GET", f"https://cloudkms.googleapis.com/v1/{encoded_key}")
            kms_iam = rest("GET", f"https://cloudkms.googleapis.com/v1/{encoded_key}:getIamPolicy?alt=json&options.requestedPolicyVersion=3")
            budget_items = paged(f"https://billingbudgets.googleapis.com/v1/billingAccounts/{quote(billing, safe='')}/budgets", "budgets")
            forwarding_rules = paged_aggregated_forwarding_rules(rest, f"https://compute.googleapis.com/compute/v1/projects/{encoded_project}/aggregated/forwardingRules")
            instance_group_managers = paged_aggregated_instance_group_managers(rest, f"https://compute.googleapis.com/compute/v1/projects/{encoded_project}/aggregated/instanceGroupManagers")
            backend_query = urlencode({"prefix": backend_values["prefix"]})
            backend_items = paged(f"https://storage.googleapis.com/storage/v1/b/{quote(backend_values['bucket'], safe='')}/o?{backend_query}", "items")

            pool_facts = []
            managers_by_link = {manager.get("selfLink"): manager for manager in instance_group_managers if isinstance(manager.get("selfLink"), str)}
            for pool in pools_payload.get("nodePools", []):
                if not isinstance(pool, dict):
                    raise ValueError("node pool REST response is invalid")
                autoscaling, config = pool.get("autoscaling"), pool.get("config")
                if not isinstance(autoscaling, dict) or not isinstance(config, dict):
                    raise ValueError("node pool REST response is invalid")
                groups = pool.get("instanceGroupUrls")
                if not isinstance(groups, list) or len(groups) != 1 or not isinstance(groups[0], str) or groups[0] not in managers_by_link:
                    raise ValueError("node pool live capacity REST response is invalid")
                target_size = managers_by_link[groups[0]].get("targetSize")
                if not isinstance(target_size, int) or isinstance(target_size, bool) or target_size < 0:
                    raise ValueError("node pool live capacity REST response is invalid")
                pool_facts.append({"name": str(pool.get("name", "")).rsplit("/", 1)[-1], "machine_type": config.get("machineType"), "spot": config.get("spot", False), "min": autoscaling.get("minNodeCount"), "max": autoscaling.get("maxNodeCount"), "current": target_size})
            registries = [{"name": str(repo.get("name", "")).rsplit("/", 1)[-1], "format": repo.get("format"), "location": "us-central1"} for repo in repositories]
            rules: dict[str, list[str]] = {}
            lifecycle = bucket.get("lifecycle", {})
            for rule in lifecycle.get("rule", []) if isinstance(lifecycle, dict) else []:
                if not isinstance(rule, dict) or not isinstance(rule.get("condition"), dict):
                    raise ValueError("bucket lifecycle REST response is invalid")
                rules[str(rule["condition"].get("age"))] = sorted(rule["condition"].get("matchesPrefix", []))
            prefix_iam = []
            model_cache_readers: list[str] = []
            for binding in bucket_iam.get("bindings", []):
                members = binding.get("members", []) if isinstance(binding, dict) else []
                if isinstance(binding, dict) and (binding.get("role") == "roles/storage.objectViewer" or any(str(member).startswith("principal") for member in members)
                        or {"allUsers", "allAuthenticatedUsers"} & set(map(str, members))):
                    accounts = [_model_reader_account(member) for member in members]
                    condition = binding.get("condition")
                    if (binding.get("role") != "roles/storage.objectViewer" or None in accounts or not isinstance(condition, dict)
                            or condition.get("expression") != _model_cache_condition(bucket_name)
                            or any(f"/projects/{project_number}/" not in member or f"/{project}.svc.id.goog/" not in member for member in members)):
                        raise ValueError("model cache IAM REST response is invalid")
                    model_cache_readers.extend(map(str, accounts))
                    continue
                if not isinstance(binding, dict) or binding.get("role") != "roles/storage.objectUser" or not isinstance(binding.get("condition"), dict):
                    continue
                expression = str(binding["condition"].get("expression", ""))
                prefix = next((candidate for candidate in _WRITABLE_PREFIXES if f"objects/{candidate}" in expression), "")
                if not prefix or not isinstance(members, list) or len(members) != 1:
                    raise ValueError("prefix IAM REST response is invalid")
                prefix_iam.append({"prefix": prefix, "gsa_sha256": hashlib.sha256(str(members[0]).removeprefix("serviceAccount:").encode()).hexdigest(), "role": binding["role"]})
            workload_identity = []
            for workload, expected in wi_outputs.items():
                if not isinstance(expected, dict):
                    raise ValueError("workload identity output is invalid")
                gsa, ksa, prefixes = expected.get("gsa"), expected.get("ksa"), expected.get("prefixes")
                if not isinstance(gsa, str) or not isinstance(ksa, str) or not isinstance(prefixes, list):
                    raise ValueError("workload identity output is invalid")
                policy = rest("POST", f"https://iam.googleapis.com/v1/projects/-/serviceAccounts/{quote(gsa, safe='@.')}:getIamPolicy", {})
                wi_members = [member for binding in policy.get("bindings", []) if isinstance(binding, dict) and binding.get("role") == "roles/iam.workloadIdentityUser" for member in binding.get("members", [])]
                # Substrate's atelet writes snapshots with the coordinator identity.
                expected_members = [ksa, f"serviceAccount:{project}.svc.id.goog[{_ATELET_IDENTITY}]"] if workload == "coordinator" else [ksa]
                if sorted(map(str, wi_members)) != sorted(expected_members):
                    raise ValueError("workload identity REST response is invalid")
                workload_identity.append({"workload": workload, "ksa": ksa.removesuffix("]").rsplit("/", 1)[-1], "ksa_member_sha256": hashlib.sha256(ksa.encode()).hexdigest(), "gsa_sha256": hashlib.sha256(gsa.encode()).hexdigest(), "prefixes": prefixes})
            kms_bindings = [binding for binding in kms_iam.get("bindings", []) if isinstance(binding, dict) and binding.get("role") == "roles/cloudkms.cryptoKeyEncrypterDecrypter"]
            if len(kms_bindings) != 1 or len(kms_bindings[0].get("members", [])) != 1:
                raise ValueError("KMS IAM REST response is invalid")
            authoritative_agent = storage_service_account.get("emailAddress")
            kms_agent = str(kms_bindings[0]["members"][0]).removeprefix("serviceAccount:")
            if not isinstance(authoritative_agent, str) or authoritative_agent != kms_agent:
                raise ValueError("Storage service agent REST response is invalid")
            if not isinstance(budget_items, list) or len(budget_items) != 1 or not isinstance(budget_items[0], dict):
                raise ValueError("budget REST response is invalid")
            budget = budget_items[0]
            amount, budget_filter = budget.get("amount", {}).get("specifiedAmount", {}), budget.get("budgetFilter", {})
            filter_projects = budget_filter.get("projects") if isinstance(budget_filter, dict) else None
            updates = budget.get("allUpdatesRule")
            notification_channels = updates.get("monitoringNotificationChannels") if isinstance(updates, dict) else None
            project_filter_matches = filter_projects == [f"projects/{project_number}"]
            notification_matches = notification_channels == [operator.get("budget_notification_target")]
            if not project_filter_matches or not notification_matches:
                raise ValueError("budget REST response is invalid")
            return {
                "project_alias_sha256": hashlib.sha256(project.encode()).hexdigest(), "project_number_sha256": hashlib.sha256(project_number.encode()).hexdigest(),
                "cluster": {"name": str(cluster.get("name", "")).rsplit("/", 1)[-1], "zone": cluster.get("location"), "workload_pool_sha256": hashlib.sha256(str(cluster.get("workloadIdentityConfig", {}).get("workloadPool", "")).encode()).hexdigest()},
                "node_pools": sorted(pool_facts, key=lambda item: str(item["name"])), "registries": registries,
                "bucket": {"name_sha256": hashlib.sha256(bucket_name.encode()).hexdigest(), "location": bucket.get("location"), "cmek_sha256": hashlib.sha256(str(bucket.get("encryption", {}).get("defaultKmsKeyName", "")).encode()).hexdigest(), "lifecycle": rules, "uniform_access": bucket.get("iamConfiguration", {}).get("uniformBucketLevelAccess", {}).get("enabled") is True},
                "kms": {"key_sha256": hashlib.sha256(str(kms.get("name", "")).encode()).hexdigest(), "rotation_seconds": int(str(kms.get("rotationPeriod", "0s")).removesuffix("s")), "gcs_service_agent_sha256": hashlib.sha256(authoritative_agent.encode()).hexdigest(), "gcs_role": kms_bindings[0]["role"]},
                "workload_identity": sorted(workload_identity, key=lambda item: str(item["workload"])), "prefix_iam": sorted(prefix_iam, key=lambda item: str(item["prefix"])),
                "model_cache_readers": sorted(model_cache_readers),
                "budget": {"currency": amount.get("currencyCode"), "amount_vnd": int(amount.get("units", 0)), "trial_credit_vnd": int(operator["trial_credit_vnd"]), "normalized_usd": 240, "thresholds": sorted(rule.get("thresholdPercent") for rule in budget.get("thresholdRules", []) if isinstance(rule, dict)), "project_number_sha256": hashlib.sha256(project_number.encode()).hexdigest(), "project_number_filter_matches": True, "notification_channel_sha256": hashlib.sha256(str(operator["budget_notification_target"]).encode()).hexdigest(), "notification_channel_matches": True},
                "backend": {"bucket_sha256": hashlib.sha256(backend_values["bucket"].encode()).hexdigest(), "prefix_sha256": hashlib.sha256(backend_values["prefix"].encode()).hexdigest(), "remote_state_present": [item.get("name") for item in backend_items] == [f"{backend_values['prefix']}/default.tfstate"]},
                "forwarding_rules": forwarding_rules,
            }
        finally:
            token = ""
            outputs = {}


def _digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError(f"Topic 22 {label} fingerprint is invalid")
    return value


def sanitize_apply_inventory(payload: object, *, revision: str | None = None) -> dict[str, object]:
    """Validate exact typed live facts and emit only sanitized readback evidence."""
    if not isinstance(payload, dict):
        raise ValueError("apply inventory is unsafe")
    required_foundation = {"project_alias_sha256", "project_number_sha256", "cluster", "node_pools", "registries", "bucket", "kms", "workload_identity", "prefix_iam", "model_cache_readers", "budget", "backend", "forwarding_rules"}
    if set(payload) != required_foundation:
        raise ValueError("foundation inventory is incomplete")
    revision = payload.get("revision") if revision is None else revision
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("apply inventory revision is invalid")
    project_alias = _digest(payload.get("project_alias_sha256"), "project alias")
    project_number = _digest(payload.get("project_number_sha256"), "project number")
    cluster = payload.get("cluster")
    if not isinstance(cluster, dict) or set(cluster) != {"name", "zone", "workload_pool_sha256"} or cluster.get("name") != "edai2" or cluster.get("zone") != "us-central1-a":
        raise ValueError("cluster inventory is invalid")
    workload_pool = _digest(cluster.get("workload_pool_sha256"), "workload pool")
    expected_pools = [{"name": "agents", "machine_type": "n2-standard-8", "spot": False, "min": 0, "max": 2, "current": 0}, {"name": "tools", "machine_type": "e2-highmem-4", "spot": False, "min": 0, "max": 2, "current": 0}]
    if payload.get("node_pools") != expected_pools or any(set(item) != {"name", "machine_type", "spot", "min", "max", "current"} for item in payload["node_pools"]):
        raise ValueError("node pool inventory is invalid")
    registries = payload.get("registries")
    if not isinstance(registries, list) or len(registries) != len(_TERRAFORM_REPOSITORIES) or any(not isinstance(item, dict) or set(item) != {"name", "format", "location"} for item in registries) or {item["name"] for item in registries} != _TERRAFORM_REPOSITORIES or any(item["format"] != "DOCKER" or item["location"] != "us-central1" for item in registries):
        raise ValueError("registry inventory is invalid")
    bucket = payload.get("bucket")
    if not isinstance(bucket, dict) or set(bucket) != {"name_sha256", "location", "cmek_sha256", "lifecycle", "uniform_access"} or bucket.get("location") != "US-CENTRAL1" or bucket.get("uniform_access") is not True or bucket.get("lifecycle") != _BUCKET_LIFECYCLE:
        raise ValueError("bucket inventory is invalid")
    bucket_name, cmek = _digest(bucket.get("name_sha256"), "bucket"), _digest(bucket.get("cmek_sha256"), "CMEK")
    kms = payload.get("kms")
    if not isinstance(kms, dict) or set(kms) != {"key_sha256", "rotation_seconds", "gcs_service_agent_sha256", "gcs_role"} or _digest(kms.get("key_sha256"), "KMS key") != cmek or kms.get("rotation_seconds") != 7_776_000 or kms.get("gcs_role") != "roles/cloudkms.cryptoKeyEncrypterDecrypter":
        raise ValueError("KMS inventory is invalid")
    _digest(kms.get("gcs_service_agent_sha256"), "GCS service agent")
    wi = payload.get("workload_identity")
    expected_ksas = {"retrieval": ("edai2-retrieval-agent", []), "drift": ("edai2-drift-agent", []), "coordinator": ("edai2-coordinator", ["agent-substrate/", "backups/"]), "workers": ("edai2-worker", ["airflow-logs/"])}
    if not isinstance(wi, list) or len(wi) != 4:
        raise ValueError("workload identity inventory is invalid")
    gsa_by_workload: dict[str, str] = {}
    for binding in wi:
        if not isinstance(binding, dict) or set(binding) != {"workload", "ksa", "ksa_member_sha256", "gsa_sha256", "prefixes"}:
            raise ValueError("workload identity inventory is invalid")
        workload = binding.get("workload")
        if workload not in expected_ksas or (binding.get("ksa"), binding.get("prefixes")) != expected_ksas[workload]:
            raise ValueError("workload identity inventory is invalid")
        _digest(binding.get("ksa_member_sha256"), "KSA member")
        gsa_by_workload[str(workload)] = _digest(binding.get("gsa_sha256"), "GSA")
    prefix_iam = payload.get("prefix_iam")
    expected_prefix_gsa = {prefix: gsa_by_workload[workload] for workload, (_ksa, prefixes) in expected_ksas.items() for prefix in prefixes}
    if not isinstance(prefix_iam, list) or len(prefix_iam) != len(expected_prefix_gsa):
        raise ValueError("prefix IAM inventory is invalid")
    for entry in prefix_iam:
        if not isinstance(entry, dict) or set(entry) != {"prefix", "gsa_sha256", "role"} or entry.get("role") != "roles/storage.objectUser" or expected_prefix_gsa.get(entry.get("prefix")) != entry.get("gsa_sha256"):
            raise ValueError("prefix IAM inventory is invalid")
    if {entry["prefix"] for entry in prefix_iam} != set(expected_prefix_gsa):
        raise ValueError("prefix IAM inventory is invalid")
    if payload.get("model_cache_readers") != list(_MODEL_CACHE_READERS):
        raise ValueError("model cache access inventory is invalid")
    budget = payload.get("budget")
    if not isinstance(budget, dict) or set(budget) != {"currency", "amount_vnd", "trial_credit_vnd", "normalized_usd", "thresholds", "project_number_sha256", "project_number_filter_matches", "notification_channel_sha256", "notification_channel_matches"} or budget.get("currency") != "VND" or budget.get("amount_vnd") != math.floor(budget.get("trial_credit_vnd", 0) * 240 / 300) or budget.get("normalized_usd") != 240 or budget.get("thresholds") != [0.5, 0.75, 0.9, 1.0] or budget.get("project_number_sha256") != project_number or budget.get("project_number_filter_matches") is not True or budget.get("notification_channel_matches") is not True:
        raise ValueError("budget inventory is invalid")
    _digest(budget.get("notification_channel_sha256"), "budget notification channel")
    backend = payload.get("backend")
    if not isinstance(backend, dict) or set(backend) != {"bucket_sha256", "prefix_sha256", "remote_state_present"} or backend.get("remote_state_present") is not True:
        raise ValueError("backend inventory is invalid")
    _digest(backend.get("bucket_sha256"), "backend bucket")
    _digest(backend.get("prefix_sha256"), "backend prefix")
    forwarding_rules = payload.get("forwarding_rules")
    if not isinstance(forwarding_rules, list) or forwarding_rules:
        raise ValueError("Topic 22 inventory must contain zero forwarding rules")
    return {
        "schema_version": 2, "result": "successful", "revision": revision,
        "zone": "us-central1-a", "project_alias_sha256": project_alias,
        "project_number_sha256": project_number,
        "cluster": {"name": "edai2", "zone": "us-central1-a", "workload_pool_sha256": workload_pool},
        "node_pools": expected_pools,
        "registries": sorted(registries, key=lambda item: str(item["name"])),
        "bucket": dict(bucket), "kms": dict(kms),
        "workload_identity": sorted(wi, key=lambda item: str(item["workload"])),
        "prefix_iam": sorted(prefix_iam, key=lambda item: str(item["prefix"])),
        "model_cache_readers": list(_MODEL_CACHE_READERS),
        "budget": dict(budget), "backend": dict(backend), "forwarding_rule_count": 0,
    }


def reduce_topic22_readbacks(readbacks: object, *, revision: str | None = None) -> dict[str, object]:
    """Reduce only the production adapter's exact typed/fingerprinted schema."""
    return sanitize_apply_inventory(readbacks, revision=revision)


_SANITIZED_APPLY_BINDINGS = {"plan_sha256", "forecast_sha256", "approval_record_sha256"}


def validate_sanitized_apply_evidence(payload: object) -> dict[str, object]:
    """Validate the single machine-evidence schema consumed by rendering and verification."""
    if not isinstance(payload, dict) or not _SANITIZED_APPLY_BINDINGS.issubset(payload):
        raise ValueError("sanitized apply evidence is incomplete")
    for name in _SANITIZED_APPLY_BINDINGS:
        _digest(payload.get(name), name.replace("_", " "))
    base = {key: value for key, value in payload.items() if key not in _SANITIZED_APPLY_BINDINGS}
    expected_keys = {
        "schema_version", "result", "revision", "zone", "project_alias_sha256",
        "project_number_sha256", "cluster", "node_pools", "registries", "bucket", "kms",
        "workload_identity", "prefix_iam", "model_cache_readers", "budget", "backend", "forwarding_rule_count",
    }
    if set(base) != expected_keys or base.get("schema_version") != 2 or base.get("result") != "successful" or base.get("forwarding_rule_count") != 0:
        raise ValueError("sanitized apply evidence schema is invalid")
    raw = {key: base[key] for key in ("project_alias_sha256", "project_number_sha256", "cluster", "node_pools", "registries", "bucket", "kms", "workload_identity", "prefix_iam", "model_cache_readers", "budget", "backend")}
    raw["forwarding_rules"] = []
    if sanitize_apply_inventory(raw, revision=str(base["revision"])) != base:
        raise ValueError("sanitized apply evidence facts are invalid")
    return payload


def _authorization_has_secret(payload: dict[str, object]) -> bool:
    """Scan the record. The approved type and service names contain the word "secret", so check those by name."""
    types, invariants = payload.get("resource_types"), payload.get("invariants")
    if not isinstance(types, list) or not isinstance(invariants, dict):
        return True
    services = invariants.get("project_services", [])
    if not set(types) <= _TERRAFORM_ALLOWED_TYPES | _TERRAFORM_ALLOWED_DATA_TYPES or not set(services) <= _TERRAFORM_SERVICES:
        return True
    return _has_secret({**payload, "resource_types": [], "invariants": {**invariants, "project_services": []}})


def _authorization_bindings(path: Path, revision: str, *, operator: dict[str, object] | None = None, workspace: Path | None = None) -> dict[str, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    expected = {"schema_version", "result", "managed_resource_count", "data_read_count", "resource_types", "invariants", "principal_fingerprints", "plan_sha256", "forecast_sha256", "revision"}
    if not isinstance(payload, dict) or set(payload) != expected or payload.get("schema_version") != 2 or payload.get("result") != "approved-for-operator-review" or payload.get("revision") != revision or _authorization_has_secret(payload):
        raise ValueError("Terraform authorization evidence is invalid")
    bindings = {
        "plan_sha256": _digest(payload.get("plan_sha256"), "approved plan"),
        "forecast_sha256": _digest(payload.get("forecast_sha256"), "forecast evidence"),
    }
    if operator is None or workspace is None:
        return {**bindings, "approval_record_sha256": hash_file(path)}
    paths = operator.get("resolved_paths") if isinstance(operator, dict) else None
    data_dir = paths.get("tf_data_dir") if isinstance(paths, dict) else None
    if not isinstance(data_dir, Path):
        raise ValueError("private Terraform approval is invalid")
    try:
        approval = json.loads((data_dir / "topic22-approval.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("private Terraform approval is invalid") from error
    forecast = workspace / "evidence" / "04_2_llm_design" / "gke" / "cost_forecast_topic22.json"
    plan = data_dir / "topic22.tfplan"
    if not isinstance(approval, dict) or set(approval) != {"operator_approved", "plan_sha256", "forecast_sha256", "revision"} or approval.get("operator_approved") is not True or not plan.is_file() or not forecast.is_file() or approval.get("revision") != revision or approval.get("plan_sha256") != bindings["plan_sha256"] or approval.get("forecast_sha256") != bindings["forecast_sha256"] or hash_file(plan) != bindings["plan_sha256"] or hash_file(forecast) != bindings["forecast_sha256"]:
        raise ValueError("private Terraform approval is invalid")
    return {**bindings, "approval_record_sha256": hash_file(data_dir / "topic22-approval.json")}


def run_topic22_cli(
    arguments: list[str] | None = None,
    *,
    terraform_runner: Callable[[list[str]], str] | None = None,
    inventory_adapter_factory: Callable[[], Topic22InventoryAdapter] | None = None,
    revision: str | None = None,
    operator_loader: Callable[[str | Path, Path], dict[str, object]] | None = None,
    billing_writer_factory: Callable[[dict[str, object]], Callable[[Path], None]] | None = None,
    workspace: Path | None = None,
) -> int:
    """Run Topic 22 evidence operations; every durable result is sanitized and atomic."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", choices=("billing", "terraform-apply"))
    parser.add_argument("--url")
    parser.add_argument("--viewport")
    parser.add_argument("--output")
    parser.add_argument("--manifest")
    parser.add_argument("--machine-evidence")
    parser.add_argument("--private-plan-sanitize", action="store_true")
    parser.add_argument("--forecast-evidence")
    parser.add_argument("--revision")
    parser.add_argument("--require-resources")
    parser.add_argument("--forbid-resources")
    parser.add_argument("--browser-storage-state")
    parser.add_argument("--terraform-inventory", action="store_true")
    parser.add_argument("--project")
    parser.add_argument("--zone")
    parser.add_argument("--operator-inputs")
    parser.add_argument("--authorization-evidence")
    parser.add_argument("--render-sanitized-terraform")
    parser.add_argument("--verify-screenshots")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(arguments)
    if not args.strict:
        raise ValueError("Topic 22 evidence requires --strict")
    if args.private_plan_sanitize:
        if not args.operator_inputs or not args.output or any((args.forecast_evidence, args.revision, args.require_resources, args.forbid_resources)):
            raise ValueError("private Terraform sanitizer requires only private bundle and output")
        sanitize_private_terraform_plan(Path(args.operator_inputs), Path(args.output), workspace=workspace or Path.cwd(), operator_loader=operator_loader or load_topic22_operator_inputs, revision=revision)
        return 0
    if args.terraform_inventory:
        if not all((args.operator_inputs, args.authorization_evidence, args.output)) or any((args.project, args.zone)):
            raise ValueError("private inventory inputs, authorization evidence, and output are mandatory")
        adapter = inventory_adapter_factory() if inventory_adapter_factory is not None else GcloudRestTopic22InventoryAdapter()
        operator = (operator_loader or load_topic22_operator_inputs)(args.operator_inputs, workspace or Path.cwd())
        raw_readback = adapter.read(Path(args.operator_inputs))
        try:
            current_revision = revision or _revision()
            sanitized = reduce_topic22_readbacks(raw_readback, revision=current_revision)
            sanitized.update(_authorization_bindings(Path(args.authorization_evidence), current_revision, operator=operator, workspace=workspace or Path.cwd()))
            validate_sanitized_apply_evidence(sanitized)
        finally:
            raw_readback = {}
        _atomic_new_json(Path(args.output), sanitized)
        return 0
    if args.verify_screenshots:
        if not args.manifest:
            raise ValueError("screenshot manifest is mandatory")
        root = Path(args.manifest).parent
        verify_topic22_screenshots(Path(args.manifest), root, args.verify_screenshots.split(","), workspace=workspace)
        return 0
    if args.capture or args.render_sanitized_terraform:
        if not all((args.output, args.manifest, args.machine_evidence)):
            raise ValueError("capture output, manifest, and machine evidence are mandatory")
        if args.viewport and args.viewport != "1600x1000":
            raise ValueError("Topic 22 capture viewport must be 1600x1000")
        machine_path = Path(args.machine_evidence)
        payload = json.loads(machine_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or _has_secret(payload):
            raise ValueError("machine evidence is unsafe")
        if args.render_sanitized_terraform:
            if Path(args.render_sanitized_terraform).resolve() != machine_path.resolve():
                raise ValueError("rendered Terraform source must match linked machine evidence")
            validate_sanitized_apply_evidence(payload)
        final_path = Path(args.output)
        root = Path(args.manifest).parent
        current_revision = revision or (payload.get("revision") if args.render_sanitized_terraform else _revision())
        if not isinstance(current_revision, str) or not re.fullmatch(r"[0-9a-f]{40}", current_revision):
            raise ValueError("capture revision is invalid")
        if args.capture == "billing":
            if args.url:
                raise ValueError("raw billing URL is forbidden on argv; use the private operator bundle")
            if not args.operator_inputs:
                raise ValueError("private billing operator inputs are mandatory")
            operator = (operator_loader or load_topic22_operator_inputs)(args.operator_inputs, Path.cwd())
            writer = (billing_writer_factory or billing_writer_from_operator)(operator)
            source, filename = f"https://console.google.com/url-sha256/{hashlib.sha256(operator['billing_console_url'].encode()).hexdigest()}", "gcp_billing_spend.png"
            proves, limitation = "A fresh redacted billing spend observation is visible.", "It does not prove future spend remains within the cap."
        else:
            writer = lambda destination: render_topic22_png(payload, destination, machine_path=machine_path)
            source, filename = "https://evidence.local/terraform-apply", "terraform_apply.png"
            proves, limitation = "A sanitized successful Terraform apply inventory is visible.", "It does not prove Kubernetes workloads are ready."
        if final_path.name != filename:
            raise ValueError("capture output filename is invalid")
        record_capture(final_path=final_path, root=root, writer=writer, source=source, revision=current_revision, visible_selectors=REQUIRED_VIEWS[filename], machine_evidence=[args.machine_evidence], proves=proves, does_not_prove=limitation, manifest_path=Path(args.manifest), workspace=workspace)
        return 0
    raise ValueError("one Topic 22 operation is required")


def build_parser() -> argparse.ArgumentParser:
    """Build the shared EDAI2 evidence CLI parser.

    Browser-only paths (Jenkins six-pages) parse with no kubeconfig/context;
    live paths still require them, and the Jenkins branch ignores them.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-observability-contract", action="store_true")
    parser.add_argument("--kubeconfig")
    parser.add_argument("--context")
    parser.add_argument("--platform-inventory", nargs="?", const="BUILD")
    parser.add_argument("--inventory-signature")
    parser.add_argument("--private-endpoint-key")
    parser.add_argument("--loopback-only", action="store_true")
    parser.add_argument("--tunnel-ttl")
    parser.add_argument("--local-port", type=int)
    parser.add_argument("--verify-model-cache")
    parser.add_argument("--private-endpoint-keys")
    parser.add_argument("--require-private-endpoint-fields")
    parser.add_argument("--output")
    parser.add_argument("--verify-private-endpoint-inventory")
    parser.add_argument("--expected-keys")
    parser.add_argument("--verify-platform-exclusions")
    parser.add_argument("--forbid")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--capture", choices=tuple(TOPIC26_CAPTURES))
    parser.add_argument("--viewport")
    parser.add_argument("--manifest")
    parser.add_argument("--machine-evidence")
    parser.add_argument("--verify-screenshots")
    parser.add_argument("--verify-jenkins-evidence")
    parser.add_argument("--expected-commit")
    parser.add_argument("--expected-jobs", type=int)
    parser.add_argument("--require-digest-chain", action="store_true")
    parser.add_argument("--require-wave-order", action="store_true")
    parser.add_argument("--verify-screenshot-topic", type=int)
    parser.add_argument("--expected-count", type=int)
    parser.add_argument("--capture-ui-set", choices=tuple(UI_SETS))
    parser.add_argument("--browser-storage-state")
    parser.add_argument("--names")
    parser.add_argument("--urls")
    parser.add_argument("--machine-root")
    parser.add_argument("--route-manifest")
    parser.add_argument("--capture-jenkins-six-pages")
    parser.add_argument("--single-browser-session", action="store_true")
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--outputs")
    parser.add_argument("--fetch-urls", default=None)
    parser.add_argument("--capture-test-evidence", action="store_true")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--capture-report")
    parser.add_argument("--html-path", type=Path, default=None)
    parser.add_argument("--capture-agent-chats", default=None)
    parser.add_argument("--chat-auth-env", default=None)
    parser.add_argument("--collect-property-crosshair", action="store_true")
    parser.add_argument("--hypothesis-target", default=None)
    parser.add_argument("--crosshair-targets", default=None)
    parser.add_argument("--per-condition-timeout", type=int, default=None)
    parser.add_argument("--per-path-timeout", type=int, default=None)
    parser.add_argument("--registry-evidence", type=Path, default=None)
    parser.add_argument("--chat-machine-evidence", type=Path, default=None)
    parser.add_argument("--https-machine-evidence", type=Path, default=None)
    parser.add_argument("--notebook-root", type=Path, default=None)
    parser.add_argument("--chat-evidence-output", type=Path, default=None)
    parser.add_argument("--verify-screenshots-only", action="store_true")
    parser.add_argument("--strict-partial", action="store_true")
    parser.add_argument("--expected-edai2-count", type=int, default=None)
    parser.add_argument("--expected-extra", action="append", default=None)
    parser.add_argument("--ui-dimensions", default=None)
    parser.add_argument("--section03-dimensions", default=None)
    parser.add_argument("--section03-manifest", default=None)
    parser.add_argument("--allow-pending-producer-topic", default=None)
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI argv without side effects; browser-only invocations need no kubeconfig."""
    return build_parser().parse_args(argv)


def main() -> int:
    topic22_flags = {
        "--capture", "--private-plan-sanitize", "--terraform-inventory",
        "--render-sanitized-terraform", "--verify-screenshots",
    }
    if topic22_flags & set(sys.argv[1:]):
        try:
            return run_topic22_cli(sys.argv[1:])
        except (OSError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError):
            raise SystemExit("TOPIC22_EVIDENCE_ERROR") from None
    parser = build_parser()
    args = parser.parse_args()
    if args.verify_screenshots_only:
        try:
            result = verify_screenshots_only(
                root=args.root,
                manifest=args.manifest,
                section03_manifest=args.section03_manifest,
                expected_edai2_count=args.expected_edai2_count,
                expected_extra=args.expected_extra,
                ui_dimensions=args.ui_dimensions or DEFAULT_UI_DIMENSIONS,
                section03_dimensions=args.section03_dimensions or DEFAULT_SECTION03_DIMENSIONS,
                output=args.output,
                strict_partial=args.strict_partial,
                allow_pending_producer_topic=args.allow_pending_producer_topic,
                workspace=Path.cwd(),
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"audit": str(args.output) if args.output else None, "summary": result["summary"]}, sort_keys=True))
        return 0
    _other_modes = (
        args.collect_property_crosshair or args.capture_test_evidence
        or args.capture_report is not None or args.capture_agent_chats is not None
        or args.capture_ui_set is not None or args.capture_jenkins_six_pages is not None
        or args.verify_screenshot_topic is not None or args.verify_jenkins_evidence is not None
        or args.verify_model_cache is not None
        or args.platform_inventory is not None or args.verify_private_endpoint_inventory is not None
        or args.verify_platform_exclusions is not None or args.private_endpoint_keys is not None
        or args.require_private_endpoint_fields is not None or args.expected_keys is not None
        or args.forbid is not None or args.verify_observability_contract
        or args.capture is not None or args.verify_screenshots is not None
        or args.verify_jenkins_evidence is not None or args.manifest is not None
        or args.section03_manifest is not None or args.expected_edai2_count is not None
        or args.expected_extra is not None or args.ui_dimensions is not None
        or args.section03_dimensions is not None
    )
    if args.root is not None and args.output is not None and not _other_modes:
        if not args.strict_partial:
            parser.error("run manifest requires --strict-partial")
        if str(args.allow_pending_producer_topic or "").strip() != PENDING_PRODUCER_TOPIC:
            parser.error("only topic 32 may be a pending producer")
        try:
            manifest = build_run_manifest(
                root=args.root,
                allow_pending_producer_topic=args.allow_pending_producer_topic,
                strict_partial=args.strict_partial,
                output=args.output,
                workspace=Path.cwd(),
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"run_manifest": str(args.output), "summary": manifest["summary"]}, sort_keys=True))
        return 0
    if args.collect_property_crosshair:
        for name in ("hypothesis_target", "crosshair_targets", "per_condition_timeout", "per_path_timeout", "output"):
            if getattr(args, name) is None:
                parser.error(f"--collect-property-crosshair requires --{name.replace('_', '-')}")
        if not args.strict:
            parser.error("--collect-property-crosshair requires --strict")

        def _run(command: list[str], timeout: int) -> dict:
            try:
                completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=timeout)
            except subprocess.TimeoutExpired as error:
                raise TimeoutError(str(error)) from error
            return {"exit_code": completed.returncode, "output": (completed.stdout + completed.stderr)[-2000:]}

        try:
            result = collect_property_crosshair(
                hypothesis_target=args.hypothesis_target,
                crosshair_targets=args.crosshair_targets.split(","),
                per_condition_timeout=args.per_condition_timeout,
                per_path_timeout=args.per_path_timeout, runner=_run, seed=0,
            )
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"properties_crosshair": str(args.output), "passed": result["passed"]}, sort_keys=True))
        return 0
    if args.capture_test_evidence:
        if not args.strict or args.viewport != "1600x1000" or args.root is None:
            parser.error("--capture-test-evidence requires --viewport 1600x1000 --root --strict")
        try:
            root = args.root
            specs = [
                ("coverage_and_api_fixtures", "Coverage report", root / "tests/coverage.json", ["total", "percent", "files"]),
                ("ep_bva", "EP/BVA report", root / "tests/ep_bva.json", ["cases", "passing"]),
                ("mutation", "Mutation report", root / "tests/mutation.json", ["score", "counts", "denominator"]),
                ("properties_crosshair", "Properties and CrossHair report", root / "tests/properties_crosshair.json", ["hypothesis", "crosshair", "status"]),
            ]
            entries = []
            for name, title, machine, keys in specs:
                try:
                    data = json.loads(machine.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as error:
                    raise ValueError(f"test machine evidence is missing: {machine.name}") from error
                rows = [(key, json.dumps(data.get(key, data))[:200]) for key in keys]
                entries.append(capture_report_view(
                    name=name, html_title=title, rows=rows, machine_files=[machine],
                    screenshots_dir=Path(args.manifest).parent if args.manifest else root / "screenshots",
                    manifest_path=Path(args.manifest) if args.manifest else root / "screenshots/ui_manifest.json",
                    revision=_revision(), page_factory=_anonymous_page_factory,
                ))
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"captured": [entry["path"] for entry in entries]}, sort_keys=True))
        return 0
    if args.capture_report is not None:
        if not args.strict or args.viewport != "1600x1000":
            parser.error("--capture-report requires --viewport 1600x1000 --strict")
        for name in ("output", "manifest", "machine_evidence"):
            if getattr(args, name) is None:
                parser.error(f"--capture-report requires --{name.replace('_', '-')}")
        filename = args.capture_report.replace("-", "_") + ".png"
        if filename not in REPORT_VIEWS:
            parser.error("report capture is limited to executed-result views")
        try:
            machine = Path(args.machine_evidence)
            html_path = args.html_path
            if html_path is None:
                candidate = machine.parent / (machine.stem.removesuffix("_stats") + ".html")
                if not candidate.is_file():
                    raise ValueError("report HTML is missing")
                html_path = candidate
            entry = record_capture(
                final_path=Path(args.output), root=Path(args.output).parent,
                writer=_tunnel_page_writer(html_path.as_uri(), REQUIRED_VIEWS[filename], _anonymous_page_factory, _TELEMETRY_SECRET),
                source=html_path.as_uri(), revision=_revision(), visible_selectors=REQUIRED_VIEWS[filename],
                machine_evidence=[str(machine)],
                proves=REPORT_PROVES[filename.removesuffix(".png")][0],
                does_not_prove=REPORT_PROVES[filename.removesuffix(".png")][1],
                manifest_path=Path(args.manifest),
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"captured": entry["path"], "sha256": entry["sha256"]}, sort_keys=True))
        return 0
    if args.capture_agent_chats is not None:
        import base64
        import os
        import urllib.request

        for name in ("outputs", "manifest", "registry_evidence", "https_machine_evidence", "notebook_root", "route_manifest", "chat_auth_env", "viewport"):
            if getattr(args, name) is None:
                parser.error(f"--capture-agent-chats requires --{name.replace('_', '-')}")
        if not args.strict or args.viewport != "1600x1000":
            parser.error("--capture-agent-chats requires --viewport 1600x1000 --strict")
        try:
            agents = args.capture_agent_chats.split(",")
            outputs = args.outputs.split(",")
            if [Path(name).name for name in outputs] != [f"kagent_{agent}_chat.png" for agent in agents]:
                raise ValueError("agent chat outputs must be exactly the three owned views")
            hosts = _route_hosts(Path(args.route_manifest))
            if "chat" not in hosts:
                raise ValueError("route manifest holds no chat host")
            credentials = os.environ.get(args.chat_auth_env, "")
            if ":" not in credentials:
                raise ValueError("--chat-auth-env must name a user:password variable")
            token = base64.b64encode(credentials.encode("utf-8")).decode("ascii")

            def chat_post(agent: str, prompt: str) -> dict:
                body = {"agent": agent, "prompt": prompt}
                request = urllib.request.Request(
                    f"https://{hosts['chat']}/v1/chat", data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Basic {token}"},
                )
                with urllib.request.urlopen(request, timeout=120) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError(f"agent chat response is invalid: {agent}")
                return payload

            entries = capture_agent_chats(
                agents=agents, urls={agent: f"https://{hosts['chat']}/agent/{agent}" for agent in agents},
                chat_post=chat_post, registry_path=Path(args.registry_evidence),
                notebooks={agent: Path(args.notebook_root) / f"{agent}_agent_mcp.ipynb" for agent in agents},
                https_evidence=Path(args.https_machine_evidence),
                chat_evidence_path=args.chat_evidence_output or Path(args.manifest).parent / "agent_chats.json",
                screenshots_dir=Path(args.manifest).parent, manifest_path=Path(args.manifest),
                revision=_revision(), page_factory=lambda: _authenticated_page_factory(_repo_root() / "tmp/edai2-gcp/browser.json"),
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"captured": [entry["path"] for entry in entries]}, sort_keys=True))
        return 0
    if args.capture_ui_set is not None:
        for name in ("route_manifest", "names", "urls", "manifest", "machine_root", "viewport"):
            if getattr(args, name) is None:
                parser.error(f"UI set capture requires --{name.replace('_', '-')}")
        if not args.strict or args.viewport != "1600x1000":
            parser.error("UI set capture requires --viewport 1600x1000 --strict")
        try:
            names = args.names.split(",")
            urls = _parse_named_urls(args.urls)
            hosts = _route_hosts(Path(args.route_manifest))
            machine_files = _ui_set_machine_files(Path(args.machine_root), names)
            for name in names:
                route = UI_SET_SPECS[name][0]
                if urls[name].split("://", 1)[1].split("/", 1)[0] != hosts.get(route):
                    raise ValueError("UI set URL host is not the manifest host")
            entries = capture_ui_set(
                names=names, urls=urls, machine_files=machine_files,
                screenshots_dir=Path(args.manifest).parent, manifest_path=Path(args.manifest),
                revision=_revision(),
                page_factory=(lambda: _authenticated_page_factory(Path(args.browser_storage_state))) if args.browser_storage_state else _anonymous_page_factory,
                page_factory_for_name=None,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"captured": [entry["path"] for entry in entries]}, sort_keys=True))
        return 0
    if args.capture_jenkins_six_pages is not None:
        for name in ("outputs", "urls", "manifest", "viewport"):
            if getattr(args, name) is None:
                parser.error(f"Jenkins capture requires --{name.replace('_', '-')}")
        if not args.strict or not args.single_browser_session or not args.no_build:
            parser.error("Jenkins capture requires --single-browser-session --no-build --strict")
        if args.viewport != "1600x1000":
            parser.error("Jenkins capture requires --viewport 1600x1000")
        try:
            outputs = args.outputs.split(",")
            if [Path(name).name for name in outputs] != [name + ".png" for name in JENKINS_PAGES]:
                raise ValueError("Jenkins outputs must be exactly the six owned pages")
            entries = capture_jenkins_six_pages(
                jobs_path=Path(args.capture_jenkins_six_pages), urls=_parse_named_urls(args.urls),
                screenshots_dir=Path(args.manifest).parent, manifest_path=Path(args.manifest),
                revision=_revision(),
                page_factory=lambda: _authenticated_page_factory(_repo_root() / "tmp/edai2-gcp/browser.json"),
                fetch_urls=_parse_named_urls(args.fetch_urls) if args.fetch_urls else None,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"captured": [entry["path"] for entry in entries]}, sort_keys=True))
        return 0
    if args.verify_screenshot_topic is not None:
        if not args.strict or args.expected_count is None or args.manifest is None:
            parser.error("screenshot topic verification requires --expected-count, --manifest, and --strict")
        try:
            result = verify_screenshot_topic(
                Path(args.manifest), Path(args.manifest).parent,
                args.verify_screenshot_topic, args.expected_count,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"verified": result}, sort_keys=True))
        return 0
    if args.verify_jenkins_evidence is not None:
        if not args.strict or args.expected_commit is None or args.expected_jobs is None:
            parser.error("Jenkins verification requires --expected-commit, --expected-jobs, and --strict")
        try:
            payload = json.loads(Path(args.verify_jenkins_evidence).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            parser.error(str(error))
        try:
            result = verify_jenkins_evidence(
                payload, expected_commit=args.expected_commit, expected_jobs=args.expected_jobs,
                require_digest_chain=args.require_digest_chain,
                require_wave_order=args.require_wave_order,
            )
        except ValueError as error:
            parser.error(str(error))
        print(json.dumps({"verified": Path(args.verify_jenkins_evidence).name, **{k: v for k, v in result.items() if k != "commit_sha"}}, sort_keys=True))
        return 0
    if args.verify_model_cache:
        if not args.strict:
            parser.error("model cache verification requires --strict")
        target = args.verify_model_cache
        try:
            payload = json.loads(Path(target).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            parser.error(str(error))
        try:
            verify_model_cache(payload)
        except ValueError as error:
            parser.error(str(error))
        print(json.dumps({"verified": Path(target).name}, sort_keys=True))
        return 0
    topic24_modes = {
        "build": args.platform_inventory == "BUILD",
        "verify_inventory": args.verify_private_endpoint_inventory is not None,
        "verify_exclusions": args.verify_platform_exclusions is not None,
    }
    topic24_inputs = (
        args.private_endpoint_keys, args.require_private_endpoint_fields, args.output,
        args.expected_keys, args.forbid,
    )
    if any(topic24_modes.values()) or any(value is not None for value in topic24_inputs):
        active = [name for name, selected in topic24_modes.items() if selected]
        if len(active) != 1:
            parser.error("Topic 24 verification selects exactly one inventory mode")
        if args.verify_private_endpoint_inventory is not None:
            if args.output is not None or args.forbid is not None:
                parser.error("--output and --forbid do not belong to inventory verification")
            if not args.strict or args.expected_keys is None:
                parser.error("inventory verification requires --expected-keys --strict")
            _require_topic24_target(parser, args.kubeconfig, args.context)
            try:
                expected = parse_key_list(args.expected_keys)
                require_exact_keys(expected, list(PRIVATE_ENDPOINT_KEYS), "expected keys")
                payload = json.loads(Path(args.verify_private_endpoint_inventory).read_text(encoding="utf-8"))
                bindings = load_service_bindings(_topic24_root() / "configs/gke/platform_service_bindings.json")
            except (OSError, json.JSONDecodeError, ValueError) as error:
                parser.error(str(error))
            try:
                verify_topic24_inventory(payload, kubeconfig=Path(args.kubeconfig), context=args.context, bindings=bindings)
            except ValueError as error:
                parser.error(str(error))
            print(json.dumps({"verified": Path(args.verify_private_endpoint_inventory).name}, sort_keys=True))
            return 0
        if args.verify_platform_exclusions is not None:
            if args.output is not None or args.expected_keys is not None:
                parser.error("--output and --expected-keys do not belong to exclusion verification")
            if not args.strict or args.forbid is None:
                parser.error("exclusion verification requires --forbid --strict")
            _require_topic24_target(parser, args.kubeconfig, args.context)
            try:
                forbidden = parse_key_list(args.forbid)
                payload = json.loads(Path(args.verify_platform_exclusions).read_text(encoding="utf-8"))
                bindings = load_service_bindings(_topic24_root() / "configs/gke/platform_service_bindings.json")
            except (OSError, json.JSONDecodeError, ValueError) as error:
                parser.error(str(error))
            try:
                verify_topic24_inventory(payload, kubeconfig=Path(args.kubeconfig), context=args.context, bindings=bindings)
                verify_platform_exclusions(payload, forbidden)
            except ValueError as error:
                parser.error(str(error))
            print(json.dumps({"verified_exclusions": Path(args.verify_platform_exclusions).name}, sort_keys=True))
            return 0
        if not args.strict or args.private_endpoint_keys is None or args.require_private_endpoint_fields is None or args.output is None:
            parser.error("inventory build requires --private-endpoint-keys, --require-private-endpoint-fields, --output, and --strict")
        _require_topic24_target(parser, args.kubeconfig, args.context)
        try:
            require_exact_keys(parse_key_list(args.private_endpoint_keys), list(PRIVATE_ENDPOINT_KEYS), "private endpoint keys")
            require_exact_keys(parse_key_list(args.require_private_endpoint_fields), sorted(PRIVATE_ENDPOINT_FIELDS), "private endpoint fields")
        except ValueError as error:
            parser.error(str(error))
        bindings_path = _topic24_root() / "configs/gke/platform_service_bindings.json"
        try:
            bindings = load_service_bindings(bindings_path)
            inventory = build_topic24_inventory(kubeconfig=Path(args.kubeconfig), context=args.context, bindings=bindings)
        except (ValueError, KeyError, TypeError, subprocess.CalledProcessError, OSError) as error:
            parser.error(f"live platform read-back failed: {bindings_path}: {error}")
        try:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        except (ValueError, subprocess.CalledProcessError, OSError) as error:
            parser.error(str(error))
        print(json.dumps({"built": Path(args.output).name}, sort_keys=True))
        return 0
    if (
        args.verify_screenshots is None
        and args.capture is None
        and args.verify_jenkins_evidence is None
        and args.verify_screenshot_topic is None
        and args.capture_ui_set is None
        and args.capture_jenkins_six_pages is None
        and not args.capture_test_evidence
        and args.capture_report is None
        and args.capture_agent_chats is None
        and not args.collect_property_crosshair
        and (not args.verify_observability_contract or not args.strict)
    ):
        parser.error("local verification requires --verify-observability-contract --strict; live capture is GCP-owned")
    if args.verify_screenshots is not None:
        if args.manifest is None:
            parser.error("--verify-screenshots requires --manifest")
        try:
            verify_topic26_screenshots(
                Path(args.manifest), Path(args.manifest).parent, args.verify_screenshots.split(",")
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"verified": args.verify_screenshots}, sort_keys=True))
        return 0
    if args.capture is not None:
        for name in (
            "kubeconfig", "context", "platform_inventory", "inventory_signature", "tunnel_ttl",
            "viewport", "output", "manifest", "machine_evidence",
        ):
            if getattr(args, name) is None:
                parser.error(f"Topic 26 capture requires --{name.replace('_', '-')}")
        if not args.loopback_only:
            parser.error("Topic 26 capture requires --loopback-only")
        if args.local_port is not None and not 1024 < args.local_port <= 65535:
            parser.error("--local-port must be an ephemeral non-privileged port")
        if (
            args.private_endpoint_key is not None
            and args.private_endpoint_key != TOPIC26_CAPTURES[args.capture]["endpoint_key"]
        ):
            parser.error("Topic 26 capture derives its own private endpoint")
        try:
            inventory = json.loads(Path(args.platform_inventory).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            parser.error(str(error))
        port = args.local_port or _ephemeral_port()
        try:
            entry = run_topic26_capture(
                capture=args.capture, kubeconfig=Path(args.kubeconfig), context=args.context,
                inventory=inventory, inventory_signature=args.inventory_signature, tunnel_ttl=args.tunnel_ttl,
                local_port=port, viewport=args.viewport, output=Path(args.output), manifest=Path(args.manifest),
                machine_evidence=Path(args.machine_evidence), revision=_revision(),
                page_factory=_anonymous_page_factory, process_factory=_subprocess_process_factory,
                reserve_port=lambda: port, readiness=_tcp_readiness(port),
            )
        except (OSError, ValueError, RuntimeError, TimeoutError) as error:
            parser.error(str(error))
        print(json.dumps({"captured": entry["path"], "sha256": entry["sha256"]}, sort_keys=True))
        return 0
    if not args.verify_observability_contract or not args.strict:
        parser.error("local verification requires --verify-observability-contract --strict; live capture is GCP-owned")
    supplied = (args.kubeconfig, args.context, args.platform_inventory, args.inventory_signature, args.private_endpoint_key, args.tunnel_ttl, args.local_port)
    if any(value is not None for value in supplied) or args.loopback_only:
        if not all(value is not None for value in supplied) or not args.loopback_only:
            parser.error("private capture inputs must be complete and loopback-only")
        _validate_gke_target(Path(args.kubeconfig), args.context)
        _validate_tunnel_ttl(args.tunnel_ttl)
        if not 1024 < args.local_port <= 65535:
            parser.error("--local-port must be an ephemeral non-privileged port")
        try:
            validate_private_endpoint(json.loads(Path(args.platform_inventory).read_text(encoding="utf-8")), args.private_endpoint_key, args.inventory_signature)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            parser.error(str(error))
    print(json.dumps({"locked_views": len(REQUIRED_VIEWS), "manifest_fields": list(MANIFEST_FIELDS), "live_capture": False}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
