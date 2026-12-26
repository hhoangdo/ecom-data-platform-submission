"""The two model releases, as Kubernetes would receive them."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
MODELS = yaml.safe_load((ROOT / "configs/llm/models.yaml").read_text(encoding="utf-8"))["models"]


@pytest.fixture(scope="module")
def overlay() -> dict[tuple[str, str], dict]:
    text = subprocess.run(
        ["kubectl", "kustomize", str(ROOT / "infra/kustomize/llmd/overlays/cpu")],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    return {(item["kind"], item["metadata"]["name"]): item for item in yaml.safe_load_all(text) if item}


def _documents(path: str) -> dict[str, dict]:
    return {item["metadata"]["name"]: item for item in yaml.safe_load_all((ROOT / path).read_text(encoding="utf-8"))}


@pytest.mark.parametrize("name, replicas", [("primary", 1), ("comparison", 0)])
def test_each_model_serves_its_own_checked_files(overlay, name: str, replicas: int) -> None:
    deployment = overlay["Deployment", f"llmd-{name}"]
    pod = deployment["spec"]["template"]["spec"]
    args = pod["containers"][0]["args"]

    assert deployment["spec"]["replicas"] == replicas
    assert args[args.index("--model") + 1] == f"/models/{name}"
    assert args[args.index("--served-model-name") + 1] == MODELS[name]["model"]
    assert {"--enable-auto-tool-choice", "--enable-prefix-caching"} <= set(args)
    assert args[args.index("--tool-call-parser") + 1] == "hermes"
    assert pod["initContainers"][0]["command"][-1] == name
    assert pod["containers"][0]["readinessProbe"]
    assert pod["nodeSelector"] == {"edai2.pool": "agents"}
    # The namespace gives a container without a CPU limit only one CPU, which is below this request.
    assert int(pod["containers"][0]["resources"]["limits"]["cpu"]) >= int(pod["containers"][0]["resources"]["requests"]["cpu"])


def test_only_the_main_model_turns_thinking_off(overlay) -> None:
    args = {name: overlay["Deployment", f"llmd-{name}"]["spec"]["template"]["spec"]["containers"][0]["args"]
            for name in ("primary", "comparison")}

    assert '{"enable_thinking": false}' in args["primary"]
    assert "--default-chat-template-kwargs" not in args["comparison"]


def test_each_model_has_a_service_and_only_the_gateway_and_prometheus_can_reach_it(overlay) -> None:
    assert overlay["Service", "llmd-router"]["spec"]["selector"] == {"app": "llmd-primary"}
    assert overlay["Service", "llmd-comparison"]["spec"]["selector"] == {"app": "llmd-comparison"}
    policy = overlay["NetworkPolicy", "llmd-gateway-only"]["spec"]
    assert policy["podSelector"]["matchExpressions"] == [
        {"key": "app", "operator": "In", "values": ["llmd-primary", "llmd-comparison"]}]


def test_the_comparison_route_reaches_the_comparison_model() -> None:
    rules = _documents("infra/agentgateway/edai2/model-route.yaml")["model-route"]["spec"]["rules"]
    routes = {rule["matches"][0]["path"]["value"]: rule for rule in rules}

    assert routes["/v1"]["backendRefs"] == [{"name": "llmd-router", "port": 8000}]
    assert routes["/comparison/v1"]["backendRefs"] == [{"name": "llmd-comparison", "port": 8000}]
    assert routes["/comparison/v1"]["filters"][0]["urlRewrite"]["path"] == {
        "type": "ReplacePrefixMatch", "replacePrefixMatch": "/v1"}


def test_the_model_configs_differ_only_where_an_experiment_needs_it() -> None:
    configs = _documents("infra/kagent/edai2/model-configs.yaml")
    main, warm, comparison = (configs[name]["spec"] for name in (
        "default-model-config", "edai2-agent-experiment", "edai2-comparison"))

    assert main["model"] == MODELS["primary"]["model"]
    assert (main["openAI"]["temperature"], main["openAI"]["topP"], main["openAI"]["seed"]) == ("0", "1", 20260715)
    assert main["openAI"]["maxTokens"] == MODELS["primary"]["max_new_tokens"]
    assert {**warm, "openAI": {**warm["openAI"], "temperature": "0"}} == main
    assert warm["openAI"]["temperature"] == "0.2"
    assert comparison["model"] == MODELS["comparison"]["model"]
    assert comparison["openAI"]["baseUrl"].endswith("/comparison/v1")
    assert {**comparison["openAI"], "baseUrl": main["openAI"]["baseUrl"]} == main["openAI"]
