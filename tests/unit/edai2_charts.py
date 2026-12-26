"""Render the pinned EDAI2 charts for the unit tests."""
from __future__ import annotations

import functools
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CHART_CACHE = ROOT / "tmp/l06/charts"
CHART_NAMES = {"postgres": "postgresql"}
NAMESPACES = {"substrate": "ate-system", **{name: name for name in (
    "kagent", "external-secrets", "cert-manager", "ingress-nginx", "keda")}}
# The release sets these. The charts do not render without them.
RELEASE_INPUTS = {"substrate": ["--set", "auth.jwt.issuer=https://issuer.example.test"]}


@functools.lru_cache(maxsize=None)
def render_chart(release: str) -> str:
    """Return the chart output at its catalog version. Use the cached package when it exists."""
    catalog = yaml.safe_load((ROOT / "infra/helm/edai2/releases.yaml").read_text(encoding="utf-8"))
    entry = next(item for item in catalog["charts"] + catalog["oci_charts"] if item["name"] == release)
    chart, repo, version = CHART_NAMES.get(release, release), entry["repo"], entry["version"]
    packages = [path for path in (CHART_CACHE / f"{chart}-{version}.tgz", CHART_CACHE / f"{chart}-v{version}.tgz") if path.is_file()]
    if packages:
        source = [str(packages[0])]
    elif repo.startswith("oci://"):
        source = [repo, "--version", version]
    else:
        source = [chart, "--repo", repo, "--version", version]
    values = ROOT / f"infra/helm/edai2/values/{release}.yaml"
    command = ["helm", "template", release, *source, "-n", NAMESPACES.get(release, "edai2"),
               *(["-f", str(values)] if values.is_file() else []), *RELEASE_INPUTS.get(release, []), "--dry-run=client"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert result.returncode == 0, f"helm template {release} failed: {result.stderr[:2000]}"
    return result.stdout
