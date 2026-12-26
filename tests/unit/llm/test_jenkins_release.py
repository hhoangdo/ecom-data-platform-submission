"""Run the real release script with fake tools, and check the licence rule and the job map."""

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
SCRIPTS = ROOT / "ci/jenkins/scripts"
COMMIT = "a" * 40
DIGEST = "sha256:" + "d" * 64
JOBS = [job["name"] for job in yaml.safe_load((ROOT / "ci/jenkins/jobs.yaml").read_text(encoding="utf-8"))["jobs"]]
SERVICES = ("edai2-retrieval-agent", "edai2-drift-agent", "edai2-coordinator")
FAKES = {
    # Each fake records its arguments. A fail-<tool> file makes the tool fail.
    "curl": 'for last; do :; done\n[[ "$last" == *metadata.google.internal* ]] || : > "$last"',
    "sha256sum": '[[ "$*" == *--check* ]] || echo "0000  file"',
    "tar": "",
    "docker": "",
    "crane": f'[[ "$1" == digest && "$2" == *docker.pkg.dev* && ! -f pushed ]] && exit 1\n[[ "$1" == push ]] && : > pushed\n[[ "$1" == digest ]] && echo "{DIGEST}"\ntrue',
    "trivy": "",
    "helm": "",
    "kubectl": "printf 'Bearer hidden-value'",
    "uv": '[[ -z "${EDAI2_SPECIALIST_A2A_KEY:-}" ]] || echo key-is-set >> calls.txt',
}

# On Windows a plain "bash" starts WSL, which can refuse to start on a busy computer. Git brings its own.
GIT_BASH = Path(shutil.which("git") or "").parents[1] / "bin/bash.exe" if os.name == "nt" else None
BASH = str(GIT_BASH) if GIT_BASH and GIT_BASH.is_file() else "bash"


@pytest.fixture
def release(tmp_path):
    """Run release.sh in an empty workspace. Tests add a fail-<tool> file or change the variables."""

    tools = tmp_path / "bin"
    tools.mkdir()
    for name, body in FAKES.items():
        script = f'#!/usr/bin/env bash\nprintf "%s\\n" "{name} $*" >> calls.txt\n[[ ! -f "fail-{name}" ]] || exit 1\n{body}\n'
        (tools / name).write_bytes(script.encode())
        (tools / name).chmod(0o755)
    variables = {
        "GIT_COMMIT": COMMIT, "AR_LOCATION": "us-central1", "GCP_PROJECT_ID": "project", "TRIVY_DB_DIR": "trivy-db",
        "EDAI2_KUBECONFIG": "kubeconfig", "EDAI2_KUBE_CONTEXT": "edai2-gke", "SUBSTRATE_BUCKET_NAME": "bucket",
    }
    (tmp_path / "trivy-db").mkdir()
    (tmp_path / "trivy-db/metadata.json").write_text("{}", encoding="utf-8")
    (tmp_path / "reports").mkdir()
    for job in JOBS:
        (tmp_path / f"reports/{job}-digest.txt").write_bytes(f"{DIGEST}\n".encode())
    source = (SCRIPTS / "release.sh").read_bytes().replace(b"\r\n", b"\n")

    def run(*arguments: str, **changes: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        # Exports go into the script because Windows variables do not reach a WSL bash.
        exports = "".join(f'export {name}="{value}"\n' for name, value in {**variables, **changes}.items())
        header = f'export PATH="$PWD/bin:$PATH"\nunset GOOGLE_APPLICATION_CREDENTIALS EDAI2_SPECIALIST_A2A_KEY\n{exports}'
        (tmp_path / "release.sh").write_bytes(source.replace(b"\n", b"\n" + header.encode(), 1))
        (tmp_path / "calls.txt").unlink(missing_ok=True)
        done = subprocess.run([BASH, "release.sh", *arguments], cwd=tmp_path, capture_output=True, text=True)
        calls = tmp_path / "calls.txt"
        return done, calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []

    run.workspace = tmp_path
    return run


def _calls(calls: list[str], tool: str) -> list[str]:
    return [call for call in calls if call.startswith(f"{tool} ")]


def _image(job: str) -> str:
    return f"us-central1-docker.pkg.dev/project/{job}/{job}"


@pytest.mark.parametrize("job", JOBS)
def test_image_path_and_build_target_match_the_registry(release, job) -> None:
    done, calls = release("build", job)
    assert done.returncode == 0, done.stderr
    build = _calls(calls, "docker")[-2]
    assert f"--tag {_image(job)}:{COMMIT}" in build
    target = re.search(r"--target (\S+)", build)[1]
    dockerfile = re.search(r"--file (\S+)", build)[1]
    assert re.search(rf"^FROM .+ AS {target}$", (ROOT / dockerfile).read_text(encoding="utf-8"), re.MULTILINE)
    assert f'"{job}"' in (ROOT / "infra/terraform/modules/artifact_registry/main.tf").read_text(encoding="utf-8")
    assert _calls(calls, "docker")[-1] == f"docker save --output artifacts/{job}.tar {_image(job)}:{COMMIT}"


def test_the_rag_job_builds_the_airflow_image(release) -> None:
    calls = release("build", "edai2-rag-index")[1]
    assert "--file infra/orchestration/airflow/Dockerfile" in _calls(calls, "docker")[-2]
    assert "--target rag " in _calls(calls, "docker")[-2]


def test_a_commit_that_is_already_in_the_registry_is_not_built_again(release) -> None:
    (release.workspace / "pushed").touch()
    done, calls = release("build", "edai2-drift-agent")
    assert done.returncode == 0, done.stderr
    assert not _calls(calls, "docker")
    assert f"crane pull {_image('edai2-drift-agent')}:{COMMIT} artifacts/edai2-drift-agent.tar" in calls


def test_push_uses_the_vm_identity_and_records_the_remote_digest(release) -> None:
    job = "edai2-drift-agent"
    (release.workspace / f"reports/{job}-digest.txt").unlink()
    done, calls = release("push", job)
    assert done.returncode == 0, done.stderr
    assert any("metadata.google.internal" in call for call in _calls(calls, "curl"))
    assert f"crane push artifacts/{job}.tar {_image(job)}:{COMMIT}" in calls
    assert (release.workspace / f"reports/{job}-digest.txt").read_text(encoding="utf-8").strip() == DIGEST


@pytest.mark.parametrize("breakage", ["key file", "no metadata server"])
def test_push_refuses_a_key_file_or_a_machine_without_an_identity(release, breakage) -> None:
    changes = {}
    if breakage == "key file":
        changes["GOOGLE_APPLICATION_CREDENTIALS"] = "/tmp/key.json"
    else:
        (release.workspace / "fail-curl").touch()
    done, calls = release("push", "edai2-drift-agent", **changes)
    assert done.returncode != 0
    assert not _calls(calls, "crane")


@pytest.mark.parametrize("job", JOBS)
def test_deploy_records_the_prior_version_then_deploys_by_digest(release, job) -> None:
    done, calls = release("deploy", job)
    assert done.returncode == 0, done.stderr
    helm = _calls(calls, "helm")[0]
    assert calls.index(helm) > next(number for number, call in enumerate(calls) if "--record-prior" in call)
    assert DIGEST in helm and _image(job) in helm
    assert "--rollback-on-failure --wait" in helm
    for path in re.findall(r"--values (\S+)", helm):
        assert (ROOT / path).is_file()
    assert ("substrate.bucketName=bucket" in helm) == (job in SERVICES)
    if job == "edai2-rag-index":
        pin = next(chart for chart in yaml.safe_load((ROOT / "infra/helm/edai2/releases.yaml").read_text(encoding="utf-8"))["charts"] if chart["name"] == "airflow")
        assert f"--repo {pin['repo']} --version {pin['version']}" in helm
        assert "--install" not in helm and "--namespace edai2" in helm
    else:
        assert f"image.tag={COMMIT}@{DIGEST}" in helm
        assert "--install" in helm and "--namespace default" in helm


@pytest.mark.parametrize("job", [job for job in JOBS if job != "edai2-rag-index"])
def test_the_chart_renders_the_digest(release, job) -> None:
    helm = _calls(release("deploy", job)[1], "helm")[0].split()
    chart = helm[helm.index(job) + 1]
    options = [item for number, name in enumerate(helm) if name in {"--values", "--set-string"} for item in helm[number:number + 2]]
    rendered = subprocess.run(["helm", "template", job, chart, *options], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert rendered.returncode == 0, rendered.stderr
    deployment = next(item for item in yaml.safe_load_all(rendered.stdout) if item and item["kind"] == "Deployment")
    assert deployment["spec"]["template"]["spec"]["containers"][0]["image"] == f"{_image(job)}:{COMMIT}@{DIGEST}"


def test_a_failed_deploy_goes_back_and_fails_the_job(release) -> None:
    (release.workspace / "fail-helm").touch()
    done, calls = release("deploy", "edai2-drift-agent")
    assert done.returncode != 0
    assert "--deploy-failed" in _calls(calls, "uv")[-1]


def test_deploy_stops_when_the_prior_version_is_unknown(release) -> None:
    (release.workspace / "fail-uv").touch()
    done, calls = release("deploy", "edai2-drift-agent")
    assert done.returncode != 0 and not _calls(calls, "helm")


@pytest.mark.parametrize("content", ["", "latest\n"])
def test_deploy_needs_a_real_digest(release, content) -> None:
    (release.workspace / "reports/edai2-drift-agent-digest.txt").write_bytes(content.encode())
    done, calls = release("deploy", "edai2-drift-agent")
    assert done.returncode != 0 and calls == []


def test_check_result_decides_the_job_result(release) -> None:
    done, calls = release("check", "edai2-coordinator")
    assert done.returncode == 0, done.stderr
    assert "check_release.py --job edai2-coordinator --prior reports/edai2-coordinator-prior.json" in calls[0]
    assert f"--digest {DIGEST} --output reports/edai2-coordinator-check.json" in calls[0]
    (release.workspace / "fail-uv").touch()
    assert release("check", "edai2-coordinator")[0].returncode != 0


def test_only_the_retrieval_check_gets_the_agent_key_and_never_prints_it(release) -> None:
    done, calls = release("check", "edai2-retrieval-agent")
    assert done.returncode == 0, done.stderr
    assert "key-is-set" in calls
    assert "hidden-value" not in done.stdout + done.stderr + "\n".join(calls)
    assert "key-is-set" not in release("check", "edai2-drift-agent")[1]


def test_each_job_runs_its_own_tests(release) -> None:
    selected = {}
    for job in JOBS:
        done, calls = release("test", job)
        assert done.returncode == 0, done.stderr
        selected[job] = re.findall(r"tests/\S+", _calls(calls, "uv")[0])
        assert selected[job] and all((ROOT / path).exists() for path in selected[job])
    services = [tuple(selected[job]) for job in JOBS if "writer" not in job]
    assert len(set(services)) == len(services)


def test_scan_stops_on_a_forbidden_licence_and_scans_all_severities(release) -> None:
    done, calls = release("scan", "edai2-drift-agent")
    assert done.returncode == 0, done.stderr
    licences = next(call for call in _calls(calls, "trivy") if "--scanners license" in call)
    assert "--severity" not in licences, "a severity filter hides GPL-3.0"
    assert any("--severity CRITICAL --exit-code 1" in call and "vuln,secret" in call for call in _calls(calls, "trivy"))
    (release.workspace / "fail-uv").touch()
    assert release("scan", "edai2-drift-agent")[0].returncode != 0


def test_unknown_job_or_step_is_refused(release) -> None:
    for arguments in (("deploy", "unknown"), ("anything", "edai2-drift-agent"), ()):
        done, calls = release(*arguments)
        assert done.returncode != 0 and calls == []


# Licences.

def _licences():
    spec = importlib.util.spec_from_file_location("check_licenses", SCRIPTS / "check_licenses.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report(name: str, *, target: str = "Python", kind: str = "license") -> dict:
    return {"Results": [
        {"Target": "debian", "Class": "os-pkgs"},
        {"Target": target, "Class": kind, "Licenses": [{"PkgName": "sample", "Name": name, "FilePath": ""}]},
    ]}


@pytest.mark.parametrize("name", [
    "GPL-3.0-only", "GPL-3.0-or-later", "AGPL-3.0", "GPLv3+", "GNU General Public License v3 (GPLv3)",
    "GNU Affero General Public License v3", "MIT AND GPL-3.0-only",
])
def test_forbidden_licences_in_added_packages_are_found(name) -> None:
    assert _licences().review(_report(name))["forbidden"]
    assert _licences().review(_report(name, target="Loose File License(s)", kind="license-file"))["forbidden"]


@pytest.mark.parametrize("name", [
    "MIT", "LGPL-3.0-only", "GNU Lesser General Public License v3 (LGPLv3)", "GPL-2.0-only", "MIT OR GPL-3.0-only",
    "GPL-3.0-or-later WITH GCC-exception-3.1",
])
def test_other_licences_pass(name) -> None:
    assert _licences().review(_report(name))["forbidden"] == []


def test_debian_gpl_is_reported_and_debian_agpl_is_forbidden() -> None:
    review = _licences().review(_report("GPL-3.0-only", target="OS Packages"))
    assert review["forbidden"] == [] and review["accepted_os_packages"] == ["sample: GPL-3.0-only"]
    assert _licences().review(_report("AGPL-3.0-only", target="OS Packages"))["forbidden"]


def test_a_report_without_licences_is_not_a_pass(tmp_path) -> None:
    empty = tmp_path / "scan.json"
    empty.write_text(json.dumps({"Results": [{"Target": "debian", "Class": "os-pkgs"}]}), encoding="utf-8")
    with pytest.raises(SystemExit):
        _licences().main([str(empty)])
    empty.write_text(json.dumps(_report("AGPL-3.0")), encoding="utf-8")
    assert _licences().main([str(empty)]) == 1
    empty.write_text(json.dumps(_report("MIT")), encoding="utf-8")
    assert _licences().main([str(empty)]) == 0


# The change map.

def _selector():
    spec = importlib.util.spec_from_file_location("select_jobs", SCRIPTS / "select_jobs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _owners(path: str) -> set[str]:
    selector = _selector()
    mapping = yaml.safe_load((ROOT / "ci/jenkins/change-map.yaml").read_text(encoding="utf-8"))
    if selector.matches(path, mapping["shared_paths"]):
        return set(mapping["all_jobs"])
    return {rule["job"] for rule in mapping["rules"] if selector.matches(path, rule["paths"])}


def test_every_llm_source_file_maps_to_a_job() -> None:
    files = [path.relative_to(ROOT).as_posix() for path in (ROOT / "src/vina_bim_shop/llm").rglob("*.py")]
    assert files
    assert [path for path in files if not _owners(path)] == []
    assert _owners("src/vina_bim_shop/llm/new_module.py") == set()


@pytest.mark.parametrize(("path", "jobs"), [
    ("src/vina_bim_shop/llm/streaming/consumer.py", {"edai2-feast-offline-writer", "edai2-feast-online-writer"}),
    ("src/vina_bim_shop/llm/adapters/feature_updates.py", {"edai2-feast-offline-writer", "edai2-feast-online-writer"}),
    ("src/vina_bim_shop/llm/adapters/operations_rag.py", {"edai2-rag-index", "edai2-retrieval-agent", "edai2-drift-agent"}),
    ("src/vina_bim_shop/llm/adapters/section03_activation.py", {"edai2-drift-agent"}),
    ("src/vina_bim_shop/llm/api/chat_page.py", {"edai2-coordinator"}),
    ("data/knowledge/operations/customer-order-frequency.md", {"edai2-rag-index"}),
])
def test_changed_files_select_the_right_jobs(path, jobs) -> None:
    assert set(_selector().select([f"M:{path}"])) == jobs


def test_pipeline_skips_unselected_jobs_and_runs_the_steps_in_order() -> None:
    pipeline = (ROOT / "ci/jenkins/pipeline.groovy").read_text(encoding="utf-8")
    skip = pipeline.index("selected-jobs.json').contains(")
    steps = [pipeline.index(f"step('{name}'") for name in ("test", "build", "scan", "push", "deploy", "check")]
    assert skip < steps[0] and steps == sorted(steps)
    assert "kubernetes {" not in pipeline and not (ROOT / "ci/jenkins/buildkit-pod.yaml").exists()
    for job in yaml.safe_load((ROOT / "ci/jenkins/jobs.yaml").read_text(encoding="utf-8"))["jobs"]:
        jenkinsfile = (ROOT / job["jenkinsfile"]).read_text(encoding="utf-8")
        assert "node('built-in')" in jenkinsfile and f".release('{job['name']}', source)" in jenkinsfile
