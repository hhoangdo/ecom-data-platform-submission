"""Topic 24: no floating `:latest` workload images in the pinned renders.

The postgres and valkey charts default to `latest`, so their values files pin
a digest instead. Any image without a fixed version fails the test.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from edai2_charts import CHART_NAMES, render_chart

ROOT = Path(__file__).resolve().parents[2]
CATALOG_FILE = ROOT / "infra/helm/edai2/releases.yaml"


_IMAGE_RE = re.compile(r"^\s*image:\s*[\"']?([^\"'\s]+)", re.MULTILINE)


def _catalog_pins() -> list[dict]:
    loaded = yaml.safe_load(CATALOG_FILE.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    charts = loaded.get("charts")
    assert isinstance(charts, list) and charts
    return charts


def _floating_images(manifest: str) -> set[str]:
    found: set[str] = set()
    for match in _IMAGE_RE.finditer(manifest):
        ref = match.group(1)
        if "@sha256:" in ref:
            continue  # digest-pinned
        # Strip a trailing @digest if a tag+digest combo is ever used.
        bare = ref.split("@")[0]
        if bare.endswith(":latest") or ":" not in bare.split("/")[-1]:
            found.add(ref)
    return found


def test_pins_cover_every_catalog_chart() -> None:
    pins = _catalog_pins()
    for entry in pins:
        release = str(entry["name"])
        assert isinstance(entry["version"], str) and entry["version"]
        assert isinstance(entry["repo"], str) and entry["repo"].startswith("https://")
    assert set(CHART_NAMES) <= {e["name"] for e in pins}


def test_no_unexpected_latest_images_in_pinned_renders() -> None:
    actual: dict[str, set[str]] = {}
    for entry in _catalog_pins():
        release = str(entry["name"])
        manifest = render_chart(release)
        floating = _floating_images(manifest)
        if floating:
            actual[release] = floating
    assert actual == {}


def test_postgres_valkey_helper_images_not_rendered() -> None:
    for release in ("postgres", "valkey"):
        manifest = render_chart(release)
        assert "os-shell" not in manifest, f"{release}: volumePermissions must stay disabled"
        assert "exporter" not in manifest, f"{release}: metrics must stay disabled"
