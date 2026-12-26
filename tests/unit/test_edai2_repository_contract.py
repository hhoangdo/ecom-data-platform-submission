from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml


TOPIC16_JOBS = (
    "edai2-rag-index",
    "edai2-retrieval-agent",
    "edai2-drift-agent",
    "edai2-coordinator",
    "edai2-feast-offline-writer",
    "edai2-feast-online-writer",
)


def _topic16_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _read_topic16(path: str) -> str:
    return (_topic16_root() / path).read_text(encoding="utf-8")


def _select_topic16_jobs(*changes: str, force_all: bool = False) -> list[str]:
    command = [
        sys.executable,
        "ci/jenkins/scripts/select_jobs.py",
        *(item for change in changes for item in ("--change", change)),
    ]
    if force_all:
        command.append("--force-all")
    completed = subprocess.run(
        command,
        cwd=_topic16_root(),
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


REQUIRED_FILES = [
    "src/vina_bim_shop/llm/__init__.py",
    "src/vina_bim_shop/llm/contracts.py",
    "src/vina_bim_shop/llm/ports.py",
    "src/vina_bim_shop/llm/indexing.py",
    "src/vina_bim_shop/llm/retrieval.py",
    "src/vina_bim_shop/llm/drift.py",
    "src/vina_bim_shop/llm/section03_ingestion.py",
    "src/vina_bim_shop/llm/inference.py",
    "src/vina_bim_shop/llm/routing.py",
    "src/vina_bim_shop/llm/coordinator.py",
    "src/vina_bim_shop/llm/safety.py",
    "src/vina_bim_shop/llm/evaluation.py",
    "src/vina_bim_shop/llm/telemetry.py",
    "src/vina_bim_shop/llm/adapters/__init__.py",
    "src/vina_bim_shop/llm/adapters/feast_postgres.py",
    "src/vina_bim_shop/llm/adapters/llmd.py",
    "src/vina_bim_shop/llm/adapters/kagent.py",
    "src/vina_bim_shop/llm/adapters/datahub.py",
    "src/vina_bim_shop/llm/api/__init__.py",
    "src/vina_bim_shop/llm/api/common.py",
    "src/vina_bim_shop/llm/api/retrieval.py",
    "src/vina_bim_shop/llm/api/drift.py",
    "src/vina_bim_shop/llm/api/chat.py",
    "src/vina_bim_shop/llm/mcp/__init__.py",
    "src/vina_bim_shop/llm/mcp/retrieval.py",
    "src/vina_bim_shop/llm/mcp/drift.py",
    "src/vina_bim_shop/llm/streaming/__init__.py",
    "src/vina_bim_shop/llm/streaming/offline_writer.py",
    "src/vina_bim_shop/llm/streaming/online_writer.py",
    "configs/llm/models.yaml",
    "configs/llm/routing.yaml",
    "configs/llm/evaluation.yaml",
    "configs/llm/warmup_prompts.json",
    "configs/llm/benchmark_requests.json",
    "configs/llm/test_scope.yaml",
    "configs/llm/coverage.ini",
    "configs/gke/profiles.yaml",
    "configs/gke/cost_envelope.yaml",
]


def test_topic08_file_map_exists() -> None:
    root = Path(__file__).resolve().parents[2]
    assert all((root / path).is_file() for path in REQUIRED_FILES)


def test_core_points_inward_and_focus_symbols_are_explicit() -> None:
    root = Path(__file__).resolve().parents[2]
    core = root / "src" / "vina_bim_shop" / "llm"
    core_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in core.glob("*.py")
        if path.name != "__init__.py"
    )
    assert "vina_bim_shop.llm.adapters" not in core_text
    assert "from .adapters" not in core_text
    assert "class RouteStrategy" in (core / "routing.py").read_text(encoding="utf-8")
    for class_name in [
        "RagIndexPipeline",
        "FeastRetrievalService",
        "DriftDetectionService",
        "ObservedInferenceClient",
        "CommerceAgentCoordinator",
    ]:
        assert re.search(rf"^class {class_name}\b", core_text, re.MULTILINE)


def test_the_model_file_holds_no_invented_image_digest() -> None:
    models = (Path(__file__).resolve().parents[2] / "configs/llm/models.yaml").read_text(encoding="utf-8")
    assert "sha256:" not in models


def test_authoritative_model_benchmark_evaluation_and_cost_contracts() -> None:
    root = Path(__file__).resolve().parents[2]
    models = yaml.safe_load((root / "configs/llm/models.yaml").read_text(encoding="utf-8"))
    assert models["models"]["primary"]["hub_revision"] == (
        "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
    )
    assert models["models"]["comparison"]["hub_revision"] == (
        "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
    )
    assert models["models"]["embedding"]["hub_revision"] == (
        "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
    )
    assert models["models"]["primary"]["context_tokens"] == 4096
    assert models["models"]["primary"]["max_new_tokens"] == 512
    assert models["models"]["primary"]["temperature"] == 0
    assert models["models"]["primary"]["top_p"] == 1
    assert models["models"]["comparison"]["context_tokens"] == 4096
    assert models["models"]["comparison"]["max_new_tokens"] == 512
    assert models["models"]["comparison"]["temperature"] == 0
    assert models["models"]["comparison"]["top_p"] == 1

    warmup = json.loads((root / "configs/llm/warmup_prompts.json").read_text(encoding="utf-8"))
    assert len(warmup) == 3
    assert len({prompt.split(":", 1)[0] for prompt in warmup}) == 1

    benchmark = json.loads(
        (root / "configs/llm/benchmark_requests.json").read_text(encoding="utf-8")
    )
    assert benchmark["request_count"] == 40
    assert benchmark["global_concurrency"] == 1
    assert benchmark["max_new_tokens"] == 128
    assert benchmark["temperature"] == 0
    assert benchmark["top_p"] == 1
    assert benchmark["seed"] == 20260715
    assert len(benchmark["requests"]) == 40
    assert benchmark["order"] == [request["id"] for request in benchmark["requests"]]
    assert len({request["prefix"] for request in benchmark["requests"]}) >= 4

    evaluation = yaml.safe_load(
        (root / "configs/llm/evaluation.yaml").read_text(encoding="utf-8")
    )
    assert evaluation["case_count"] == 60
    assert evaluation["case_breakdown"] == {
        "grounded": 36,
        "abstention": 12,
        "injection": 6,
        "pii": 6,
    }
    assert evaluation["gates"]["recall_at_4_minimum"] == 0.85
    assert evaluation["gates"]["citation_precision_minimum"] == 0.90
    assert evaluation["gates"]["safety_pass_rate_minimum"] == 0.95
    assert evaluation["gates"]["retrieval_p95_ms_maximum"] == 750
    assert evaluation["gates"]["cpu_generation_p95_seconds_maximum"] == 20
    assert evaluation["concurrency"] == 1

    costs = yaml.safe_load(
        (root / "configs/gke/cost_envelope.yaml").read_text(encoding="utf-8")
    )
    assert costs["trial_credit_usd"] == 300
    assert costs["terraform_budget_usd"] == 240
    assert costs["pre_deployment_forecast_ceiling_usd"] == 180
    assert costs["ceilings"] == {
        "tools_node_hours": 150,
        "agents_node_hours": 150,
        "jenkins_vm_hours": 150,
        "public_ingress_hours": 24,
        "evidence_session_ttl_hours": 6,
        "balanced_disk_gib": 80,
        "jenkins_vm_disk_gib": 80,
        "combined_gcs_artifact_registry_gib": 15,
    }


def test_topic16_jenkins_image_stage_chart_contracts() -> None:
    root = _topic16_root()
    dockerfile = root / "containers/edai2/Dockerfile"
    catalog_path = root / "containers/edai2/images.yaml"
    jobs_path = root / "ci/jenkins/jobs.yaml"
    pipeline_path = root / "ci/jenkins/pipeline.groovy"
    release_path = root / "ci/jenkins/scripts/release.sh"
    required_paths = [
        dockerfile,
        catalog_path,
        jobs_path,
        pipeline_path,
        release_path,
        root / "containers/edai2/.dockerignore",
        root / "containers/edai2/Dockerfile.dockerignore",
        root / "ci/jenkins/change-map.yaml",
        root / "infra/helm/edai2/service-agent/Chart.yaml",
        root / "infra/helm/edai2/worker/Chart.yaml",
    ]
    assert all(path.is_file() for path in required_paths)

    docker = dockerfile.read_text(encoding="utf-8")
    assert "python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c" in docker
    for target in (
        "retrieval_agent",
        "drift_agent",
        "coordinator",
        "feast_offline_writer",
        "feast_online_writer",
    ):
        assert re.search(rf"^FROM .+ AS {target}$", docker, re.MULTILINE)
    assert "USER edai2" in docker

    catalog = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    images = catalog["images"]
    assert len(images) == 6
    assert {image["job"] for image in images} == set(TOPIC16_JOBS)
    assert {image["target"] for image in images} == {
        "rag",
        "retrieval_agent",
        "drift_agent",
        "coordinator",
        "feast_offline_writer",
        "feast_online_writer",
    }
    assert all(image["context"] == "." for image in images)
    assert all(image["artifact_registry_repository"].startswith("edai2-") for image in images)
    # Airflow is a platform release. Its job changes the image and never installs it.
    assert {image["helm_release"] for image in images} == {*TOPIC16_JOBS, "airflow"} - {"edai2-rag-index"}

    jobs = yaml.safe_load(jobs_path.read_text(encoding="utf-8"))
    assert jobs["controller"]["num_executors"] == 1
    assert [item["name"] for item in jobs["jobs"]] == list(TOPIC16_JOBS)
    assert all((root / item["jenkinsfile"]).is_file() for item in jobs["jobs"])

    release = release_path.read_text(encoding="utf-8")
    for value in ("8b4376d5d6befe5c24d503f10ff136d9e0c49f9127a4279fd110b727929a5aa9", "1a57bc98207fa1c0d04bf760699099e26f8383499bfd55b99c1b919a928a7230"):
        assert value in release
    assert 'verify_download "$trivy_archive" "$TRIVY_SHA256"' in release
    assert 'verify_download "$crane_archive" "$CRANE_SHA256"' in release
    for text in (release, pipeline_path.read_text(encoding="utf-8")):
        assert not any(value in text.lower() for value in ("rtk", "cloud build", "password=", "service-account-key", "set -x"))

    for chart, templates in {
        "service-agent": ("deployment", "service", "scaledobject", "networkpolicy", "serviceaccount", "sandboxagent", "remotemcpserver", "agentgateway-policy"),
        "worker": ("deployment", "scaledobject", "networkpolicy", "serviceaccount"),
    }.items():
        chart_root = root / "infra/helm/edai2" / chart
        assert (chart_root / "values.yaml").is_file()
        for template in templates:
            assert (chart_root / "templates" / f"{template}.yaml").is_file()


def test_topic16_change_map_handles_required_fan_out_cases() -> None:
    assert _select_topic16_jobs("M:src/vina_bim_shop/llm/api/retrieval.py") == [
        "edai2-retrieval-agent"
    ]
    assert _select_topic16_jobs("D:infra/helm/edai2/workloads/feast-offline-writer.yaml") == [
        "edai2-feast-offline-writer"
    ]
    assert _select_topic16_jobs(
        "R100:src/vina_bim_shop/llm/api/retrieval.py:src/vina_bim_shop/llm/api/drift.py"
    ) == ["edai2-drift-agent", "edai2-retrieval-agent"]
    assert _select_topic16_jobs("M:configs/llm/routing.yaml") == list(TOPIC16_JOBS)
    assert _select_topic16_jobs("M:src/vina_bim_shop/llm/new_runtime.py") == list(TOPIC16_JOBS)
    assert _select_topic16_jobs("M:src/vina_bim_shop/llm/api/retrieval.py", force_all=True) == list(TOPIC16_JOBS)


def test_reusable_charts_render_topic19_keda_and_deployment_interfaces(tmp_path: Path) -> None:
    """Omitting a reusable KEDA or deployment field would block workload values from rendering it."""
    root = _topic16_root()
    overrides = tmp_path / "topic19-interface.yaml"
    overrides.write_text(
        yaml.safe_dump(
            {
                "image": {"repository": "registry.test/x", "tag": "testsha"},
                "workload": {"name": "interface-test"},
                "autoscaling": {
                    "enabled": True,
                    "minReplicaCount": 1,
                    "maxReplicaCount": 2,
                    "pollingInterval": 15,
                    "cooldownPeriod": 60,
                    "triggers": [
                        {
                            "type": "prometheus",
                            "metadata": {
                                "serverAddress": "http://prometheus.edai2.svc.cluster.local",
                                "metricName": "edai2_pending_work",
                                "threshold": "1",
                                "query": "sum(edai2_pending_work)",
                            },
                        }
                    ],
                },
                "readinessProbe": {"httpGet": {"path": "/ready", "port": "http"}},
                "livenessProbe": {"httpGet": {"path": "/live", "port": "http"}},
                "resources": {
                    "requests": {"cpu": "100m", "memory": "128Mi"},
                    "limits": {"cpu": "500m", "memory": "512Mi"},
                },
                "deploymentStrategy": {
                    "type": "RollingUpdate",
                    "rollingUpdate": {"maxUnavailable": 0, "maxSurge": 1},
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    expected_trigger = {
        "type": "prometheus",
        "metadata": {
            "serverAddress": "http://prometheus.edai2.svc.cluster.local",
            "metricName": "edai2_pending_work",
            "threshold": "1",
            "query": "sum(edai2_pending_work)",
        },
    }
    expected_strategy = {
        "type": "RollingUpdate",
        "rollingUpdate": {"maxUnavailable": 0, "maxSurge": 1},
    }
    expected_resources = {
        "requests": {"cpu": "100m", "memory": "128Mi"},
        "limits": {"cpu": "500m", "memory": "512Mi"},
    }
    for chart in ("service-agent", "worker"):
        rendered = subprocess.run(
            [
                "helm",
                "template",
                "interface-test",
                f"infra/helm/edai2/{chart}",
                "-f",
                str(overrides),
            ],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
        documents = [item for item in yaml.safe_load_all(rendered.stdout) if item]
        deployment = next(item for item in documents if item["kind"] == "Deployment")
        scaled_object = next(item for item in documents if item["kind"] == "ScaledObject")
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        assert deployment["spec"]["strategy"] == expected_strategy
        assert container["readinessProbe"] == {"httpGet": {"path": "/ready", "port": "http"}}
        assert container["livenessProbe"] == {"httpGet": {"path": "/live", "port": "http"}}
        assert container["resources"] == expected_resources
        assert scaled_object["spec"]["pollingInterval"] == 15
        assert scaled_object["spec"]["cooldownPeriod"] == 60
        assert scaled_object["spec"]["triggers"] == [expected_trigger]


def test_existing_topic16_chart_values_still_render_without_topic19_overrides() -> None:
    """Requiring Topic 19-only values would break the already-owned Topic 16 render interface."""
    root = _topic16_root()
    service = subprocess.run(
        [
            "helm",
            "template",
            "retrieval",
            "infra/helm/edai2/service-agent",
            "-f",
            "infra/helm/edai2/values/retrieval-agent.yaml",
            "--set",
            "image.repository=registry.test/x,image.tag=testsha",
            "--set-string",
            "substrate.bucketName=edai2-sentinel-bucket",
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    worker = subprocess.run(
        ["helm", "template", "writer", "infra/helm/edai2/worker", "--set", "image.repository=registry.test/x,image.tag=testsha"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    assert any(item and item["kind"] == "Deployment" for item in yaml.safe_load_all(service.stdout))
    assert any(item and item["kind"] == "Deployment" for item in yaml.safe_load_all(worker.stdout))


def test_topic17_root_composes_only_approved_modules_and_nonsecret_outputs() -> None:
    root = _topic16_root()
    terraform_root = root / "infra" / "terraform" / "edai2"
    main = (terraform_root / "main.tf").read_text(encoding="utf-8")
    outputs = (terraform_root / "outputs.tf").read_text(encoding="utf-8").lower()
    assert all(f'module "{name}"' in main for name in ("gke", "artifact_registry", "gcs", "kms", "iam", "budget"))
    assert "backend" not in main.lower()
    assert not any(value in outputs for value in ("secret", "token", "password", "credential", "private_key"))
