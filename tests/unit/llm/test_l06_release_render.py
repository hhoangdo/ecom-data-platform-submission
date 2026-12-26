"""The release bundle that G02 installs, rendered from example inputs."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
INPUTS = json.loads((ROOT / "configs/gke/release-inputs.example.json").read_text(encoding="utf-8"))
# On Windows a plain "bash" starts WSL, which does not receive these variables. Git brings its own.
GIT_BASH = Path(shutil.which("git") or "").parents[1] / "bin/bash.exe" if os.name == "nt" else None
BASH = str(GIT_BASH) if GIT_BASH and GIT_BASH.is_file() else shutil.which("bash")
AGENTS_TAINT = {"key": "edai2.pool", "operator": "Equal", "value": "agents", "effect": "NoSchedule"}


def _load(path: str):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


render_release = _load("scripts/llm/render_release.py")


@pytest.fixture(scope="module")
def bundle(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("release") / "bundle"
    render_release.write_bundle(INPUTS, path)
    return path


def _documents(path: Path) -> list[dict]:
    return [item for item in yaml.safe_load_all(path.read_text(encoding="utf-8")) if item]


@pytest.fixture(scope="module")
def rendered(bundle: Path) -> dict[str, list[dict]]:
    return render_release.load_bundle(bundle)


def test_the_bundle_passes_every_check(rendered) -> None:
    assert render_release.problems(rendered, INPUTS) == []


def test_every_catalog_chart_is_in_the_bundle_with_its_recorded_hash(bundle: Path) -> None:
    catalog = yaml.safe_load((ROOT / "infra/helm/edai2/releases.yaml").read_text(encoding="utf-8"))
    names = {item["name"] for item in catalog["charts"] + catalog["oci_charts"]}
    assert {path.stem for path in (bundle / "charts").glob("*.tgz")} == names
    assert all(re.fullmatch(r"[0-9a-f]{64}", item["package_sha256"]) for item in catalog["charts"] + catalog["oci_charts"])


def test_a_changed_chart_package_is_refused(tmp_path: Path) -> None:
    package = tmp_path / "keda-2.17.2.tgz"
    package.write_bytes(b"changed")
    with pytest.raises(ValueError, match="keda"):
        render_release.check_package(package, {"name": "keda", "package_sha256": "0" * 64})


def test_the_inputs_reach_the_files_that_need_them(rendered) -> None:
    address = INPUTS["ingress_address"]
    hosts = {rule["host"] for item in rendered["ingress"] if item["kind"] == "Ingress" for rule in item["spec"]["rules"]}
    assert hosts and all(host.endswith(f".{address}.sslip.io") for host in hosts)
    store = next(item for item in rendered["external-secrets-entries"] if item["kind"] == "ClusterSecretStore")
    assert store["spec"]["provider"]["gcpsm"]["projectID"] == INPUTS["project_id"]
    controller = next(item for item in rendered["ingress-nginx"] if item["kind"] == "Service" and item["spec"].get("type") == "LoadBalancer")
    assert controller["spec"]["loadBalancerIP"] == address
    config = next(item for item in rendered["model"] if item["metadata"]["name"] == "edai2-release-inputs")
    assert config["data"] == {"bucket_name": INPUTS["bucket_name"]}
    subjects = [subject["name"] for item in rendered["deploy-rights"] for subject in item.get("subjects", [])]
    assert set(subjects) == {INPUTS["jenkins_service_account_email"]}


def test_substrate_trusts_this_cluster_and_uses_the_snapshot_account(rendered) -> None:
    items = {(item["kind"], item["metadata"]["name"]): item for item in rendered["substrate"]}
    api = items["Deployment", "ate-api-server-deployment"]["spec"]["template"]["spec"]["containers"][0]
    issuer = "https://container.googleapis.com/v1/projects/{project_id}/locations/{zone}/clusters/{cluster_name}".format(**INPUTS)
    assert f"--client-jwt-issuer={issuer}" in api["args"]
    assert "--client-jwt-ca-cert=" in api["args"]
    assert items["ServiceAccount", "atelet"]["metadata"]["annotations"] == {
        "iam.gke.io/gcp-service-account": f"edai2-coordinator@{INPUTS['project_id']}.iam.gserviceaccount.com"}


def test_only_agent_work_enters_the_agents_pool(rendered) -> None:
    allowed = set()
    for items in rendered.values():
        for item in items:
            pod = render_release.pod_spec(item)
            if pod and AGENTS_TAINT in (pod.get("tolerations") or []):
                assert pod["nodeSelector"]["edai2.pool"] == "agents"
                allowed.add(item["metadata"]["name"])
    assert allowed == {"llmd-primary", "llmd-comparison", "atelet"}


def test_the_autoscaler_can_find_each_pools_pods() -> None:
    pools = [item for item in _documents(ROOT / "infra/kagent/edai2/worker-pools.yaml") if item["kind"] == "WorkerPool"]
    assert {pool["spec"]["selector"] for pool in pools} == {f"ate.dev/worker-pool={pool['metadata']['name']}" for pool in pools}
    patch = json.loads((ROOT / "infra/kagent/edai2/workerpool-scale-patch.json").read_text(encoding="utf-8"))
    assert {"op": "add", "path": "/spec/versions/0/subresources/scale/labelSelectorPath", "value": ".spec.selector"} in patch


def _deployment(**pod) -> dict:
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "sample", "namespace": "edai2"},
            "spec": {"template": {"spec": {"containers": [{"name": "app", "image": "example.test/app:1"}], **pod}}}}


@pytest.mark.parametrize("item, expected", [
    ({"kind": "ConfigMap", "metadata": {"name": "a"}, "data": {"x": "__INGRESS_IP__"}}, "placeholder"),
    (_deployment(containers=[{"name": "app", "image": "example.test/app@sha256:" + "1" * 64}]), "digest"),
    (_deployment(containers=[{"name": "app", "image": "example.test/app:latest"}]), "version"),
    (_deployment(containers=[{"name": "app", "image": "example.test/app"}]), "version"),
    (_deployment(containers=[{"name": "app", "image": "us-docker.pkg.dev/another-project/app/app:1"}]), "another-project"),
    ({"kind": "ServiceAccount", "metadata": {"name": "a", "annotations": {"x": "a@another-project.iam.gserviceaccount.com"}}}, "another-project"),
    (_deployment(volumes=[{"name": "v", "secret": {"secretName": "absent"}}]), "Secret edai2/absent"),
    (_deployment(containers=[{"name": "app", "image": "example.test/app:1", "env": [
        {"name": "K", "valueFrom": {"secretKeyRef": {"name": "postgres", "key": "absent"}}}]}]), "Secret edai2/postgres has no key absent"),
    (_deployment(volumes=[{"name": "v", "configMap": {"name": "absent"}}]), "ConfigMap edai2/absent"),
    ({"kind": "Service", "metadata": {"name": "a", "namespace": "edai2"}, "spec": {"type": "LoadBalancer"}}, "public"),
])
def test_each_check_rejects_a_bad_sample(rendered, item: dict, expected: str) -> None:
    found = render_release.problems({**rendered, "sample": [item]}, INPUTS)
    assert len(found) == 1 and expected in found[0], found


def test_a_secret_must_have_an_entry_in_secret_manager(rendered) -> None:
    item = {"kind": "ExternalSecret", "metadata": {"name": "a", "namespace": "edai2"}, "spec": {
        "target": {"name": "a"}, "data": [{"secretKey": "k", "remoteRef": {"key": "edai2-absent", "property": "p"}}]}}
    assert ["edai2-absent" in line for line in render_release.problems({**rendered, "sample": [item]}, INPUTS)] == [True]


@pytest.mark.parametrize("field, value", [
    ("project_id", "Bad Project"), ("ingress_address", "10.0.0.1"), ("ingress_address", "text"),
    ("certificate_issuer", "self-signed"), ("jenkins_service_account_email", "person@example.com"), ("bucket_name", ""),
])
def test_bad_inputs_are_refused(field: str, value: str) -> None:
    with pytest.raises(ValueError, match=field):
        render_release.check_inputs({**INPUTS, field: value})


def test_missing_and_unknown_inputs_are_refused() -> None:
    with pytest.raises(ValueError, match="zone"):
        render_release.check_inputs({key: value for key, value in INPUTS.items() if key != "zone"})
    with pytest.raises(ValueError, match="password"):
        render_release.check_inputs({**INPUTS, "password": "x"})


# The install script

PHASES = ["base", "operators", "secrets", "telemetry", "data", "model", "agents", "airflow", "access", "scaling"]


@pytest.fixture()
def run_install(bundle: Path, tmp_path: Path):
    """Run one phase with fake kubectl, helm and python programs that only record their arguments."""
    tools = tmp_path / "bin"
    tools.mkdir()
    log = tmp_path / "log.txt"
    for name in ("kubectl", "helm", "python"):
        (tools / name).write_bytes(f'#!/usr/bin/env bash\necho "{name} $*" >> "$LOG_FILE"\n'.encode())
        (tools / name).chmod(0o755)

    def run(phase: str, **extra) -> tuple[int, list[str], str]:
        log.write_text("", encoding="utf-8")
        script = 'export PATH="$(cd "$TOOLS" && pwd):$PATH"; exec bash scripts/gke/install_release.sh "$@"'
        environment = {**os.environ, "TOOLS": tools.as_posix(), "LOG_FILE": log.as_posix(),
                       "EDAI2_KUBECONFIG": "/config/kube", "EDAI2_KUBE_CONTEXT": "edai2-gke", "EDAI2_PYTHON": "python", **extra}
        done = subprocess.run([BASH, "-c", script, "install", phase, bundle.as_posix()], cwd=ROOT, env=environment,
                              capture_output=True, text=True, timeout=60)
        return done.returncode, log.read_text(encoding="utf-8").splitlines(), done.stderr
    return run


needs_bash = pytest.mark.skipif(BASH is None, reason="bash is not installed")


@needs_bash
def test_every_command_names_its_cluster_and_every_file_exists(run_install, bundle: Path) -> None:
    installed = set()
    for phase in PHASES:
        code, commands, errors = run_install(phase)
        assert code == 0, (phase, errors)
        assert commands, phase
        for command in commands:
            assert "/config/kube" in command and "edai2-gke" in command, command
            for word in command.split():
                if word.startswith(bundle.as_posix()):
                    assert Path(word).exists(), word
            if command.startswith("helm upgrade"):
                installed.add(command.split()[3])
    assert installed == {path.stem for path in (bundle / "charts").glob("*.tgz")}


@needs_bash
def test_the_first_airflow_install_does_not_wait(run_install) -> None:
    _, commands, _ = run_install("airflow")
    install = next(command for command in commands if command.startswith("helm upgrade"))
    assert "--wait" not in install.split()


@needs_bash
def test_unknown_phases_and_missing_cluster_settings_stop_the_script(run_install) -> None:
    assert run_install("everything")[0] != 0
    code, commands, _ = run_install("base", EDAI2_KUBECONFIG="")
    assert code != 0 and commands == []


@needs_bash
def test_agents_wait_for_the_model_and_the_scale_fix_comes_before_the_pools(run_install) -> None:
    _, commands, _ = run_install("agents")
    text = "\n".join(commands)
    assert text.index("workerpool-scale-patch.json") < text.index("manifests/agents.yaml") < text.index("edai2-coordinator-deployment")
    assert text.index("helm upgrade --install substrate ") < text.index("helm upgrade --install kagent ")
