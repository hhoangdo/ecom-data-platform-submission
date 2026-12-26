from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.gke.topic24_postrender import render


ROOT = Path(__file__).resolve().parents[2]
GSA_EMAIL = "edai2-coordinator@example.iam.gserviceaccount.com"


def atelet_service_account() -> dict:
    return {"apiVersion": "v1", "kind": "ServiceAccount",
            "metadata": {"name": "atelet", "namespace": "ate-system"}}


def test_optional_atelet_wi_annotation_applies_only_to_existing_service_account() -> None:
    original = [atelet_service_account(), {"apiVersion": "apps/v1", "kind": "DaemonSet",
        "metadata": {"name": "atelet", "namespace": "ate-system"},
        "spec": {"template": {"metadata": {"labels": {"app": "atelet"}}, "spec": {}}}}]
    adapted = render(original, atelet_wi_annotation=GSA_EMAIL)
    assert adapted[0]["metadata"]["annotations"] == {"iam.gke.io/gcp-service-account": GSA_EMAIL}
    assert "annotations" not in adapted[1]["spec"]["template"]["metadata"]
    assert original[0]["metadata"] == {"name": "atelet", "namespace": "ate-system"}


def test_atelet_wi_annotation_is_optional_and_requires_existing_service_account() -> None:
    assert render([atelet_service_account()])[0] == atelet_service_account()
    with pytest.raises(ValueError, match="atelet ServiceAccount"):
        render([], atelet_wi_annotation=GSA_EMAIL)
    with pytest.raises(ValueError, match="service-account email"):
        render([atelet_service_account()], atelet_wi_annotation="principal://bad")


def test_substrate_values_use_chart_supported_gcs_backend_without_ignored_fields() -> None:
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/substrate.yaml").read_text(encoding="utf-8"))
    assert values["atelet"]["storageBackend"] == "gcs"
    assert "gcsPrefix" not in values["atelet"]
    assert "image" not in values["atelet"]

