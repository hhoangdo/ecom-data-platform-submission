from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
OVERLAY = ROOT / "infra/kustomize/llmd/overlays/cpu"
ROUTES = {
    "model-route": ("model-route", "/v1", "llmd-router", None, 8000),
    "retrieval-mcp": ("retrieval-mcp-route", "/mcp/retrieval", "retrieval-agent", None, 8080),
    "drift-mcp": ("drift-mcp-route", "/mcp/drift", "drift-agent", None, 8080),
    "coordinator-specialist": (
        "coordinator-specialist-route", "/a2a/specialist", "kagent-controller", "kagent", 8083
    ),
    "facade-coordinator": (
        "facade-coordinator-route", "/a2a/coordinator", "kagent-controller", "kagent", 8083
    ),
}
SECRET_NAMES = {
    "model-route": "gateway-auth-model-route",
    "retrieval-mcp": "gateway-auth-retrieval-mcp",
    "drift-mcp": "gateway-auth-drift-mcp",
    "coordinator-specialist": "gateway-auth-coordinator-specialist",
    "facade-coordinator": "gateway-auth-facade-coordinator",
}
CPU_IMAGE = "ghcr.io/llm-d/llm-d-cpu:v0.7.0@sha256:f4abcce2b3a3c00521d220dfeabe7aeb5b800823451f8f49fc2b3f9cb5441584"
CACHE_INIT_IMAGE = "python:3.14.8-slim-trixie@sha256:cfe2e24a75302a15934d37c2d86412893c0aa934dc3a97cbb439d04c01890ca9"


def documents(path: Path) -> list[dict]:
    return [item for item in yaml.safe_load_all(path.read_text(encoding="utf-8")) if item]


def load_cache_initializer(name: str):
    script_path = OVERLAY / "cache-init.py"
    module_spec = importlib.util.spec_from_file_location(name, script_path)
    assert module_spec and module_spec.loader
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


def test_rendered_cache_manifest_is_mounted_at_the_initializer_path() -> None:
    rendered = subprocess.run(
        ["kubectl", "kustomize", str(OVERLAY)],
        capture_output=True, text=True, check=True,
    ).stdout
    docs = [item for item in yaml.safe_load_all(rendered) if item]
    primary = next(item for item in docs if item["kind"] == "Deployment" and item["metadata"]["name"] == "llmd-primary")
    manifest = next(item for item in docs if item["kind"] == "ConfigMap" and item["metadata"]["name"] == "llmd-model-cache-manifest")
    assert manifest["metadata"].get("namespace") == primary["metadata"]["namespace"] == "edai2"
    module = load_cache_initializer("cache_init_rendered_mount")
    assert manifest["data"][module.MANIFEST_PATH.name].encode() == (OVERLAY / "model-cache-manifest.json").read_bytes()
    volume = next(item for item in primary["spec"]["template"]["spec"]["volumes"] if item["name"] == "model-cache-manifest")
    assert volume["configMap"]["name"] == manifest["metadata"]["name"]
    init = primary["spec"]["template"]["spec"]["initContainers"][0]
    mount = next(item for item in init["volumeMounts"] if item["name"] == "model-cache-manifest")
    assert Path(mount["mountPath"]) / module.MANIFEST_PATH.name == module.MANIFEST_PATH


def test_gateway_auth_has_five_route_scoped_allow_pairs_and_twenty_denials() -> None:
    policies = documents(ROOT / "infra/agentgateway/edai2/policies.yaml")
    assert len(policies) == 5
    observed = set()
    for policy in policies:
        assert policy["kind"] == "AgentgatewayPolicy"
        spec = policy["spec"]
        route_name, *_ = ROUTES[policy["metadata"]["name"].removeprefix("auth-")]
        assert spec["targetRefs"] == [{
            "group": "gateway.networking.k8s.io", "kind": "HTTPRoute", "name": route_name
        }]
        auth = spec["traffic"]["apiKeyAuthentication"]
        assert auth["mode"] == "Strict"
        assert auth["secretSelector"] == {
            "matchLabels": {"edai2.gateway-auth-route": policy["metadata"]["name"].removeprefix("auth-")}
        }
        logical_route = policy["metadata"]["name"].removeprefix("auth-")
        authorization = spec["traffic"]["authorization"]
        assert authorization["action"] == "Require"
        assert authorization["policy"]["matchExpressions"] == [
            f"apiKey.route == '{logical_route}'"
        ]
        if logical_route == "model-route":
            # The gateway removes the caller's key, then adds the model server's own key.
            assert spec["backend"]["auth"] == {"secretRef": {"name": "kagent-model-route-key"}}
        observed.add((policy["metadata"]["name"].removeprefix("auth-"), route_name))
    assert observed == {(name, details[0]) for name, details in ROUTES.items()}
    allowed_pairs = set()
    for policy in policies:
        route = policy["metadata"]["name"].removeprefix("auth-")
        expression = policy["spec"]["traffic"]["authorization"]["policy"]["matchExpressions"][0]
        for credential_route in ROUTES:
            if expression == f"apiKey.route == '{credential_route}'":
                allowed_pairs.add((route, credential_route))
    assert allowed_pairs == {(route, route) for route in ROUTES}
    assert len(allowed_pairs) == 5
    assert len(ROUTES) ** 2 - len(allowed_pairs) == 20


def test_private_routes_rewrite_service_paths_and_never_route_back_to_gateway() -> None:
    routes = {
        item["metadata"]["name"]: item
        for path in (
            ROOT / "infra/agentgateway/edai2/model-route.yaml",
            ROOT / "infra/agentgateway/edai2/mcp-routes.yaml",
            ROOT / "infra/agentgateway/edai2/a2a-routes.yaml",
        )
        for item in documents(path)
    }
    for logical_name, (route_name, prefix, backend, namespace, port) in ROUTES.items():
        route = routes[route_name]
        rule = route["spec"]["rules"][0]
        assert rule["matches"] == [{"path": {"type": "PathPrefix", "value": prefix}}]
        assert rule["backendRefs"] == [{"name": backend, "port": port, **({"namespace": namespace} if namespace else {})}]
        if logical_name == "model-route":
            assert "filters" not in rule
        else:
            assert rule["filters"] == [{
                "type": "URLRewrite",
                "urlRewrite": {"path": {"type": "ReplacePrefixMatch", "replacePrefixMatch": "/mcp" if "mcp" in logical_name else "/api/a2a-sandboxes"}},
            }]
        assert all(ref["name"] != "edai2-private-gateway" for item in route["spec"]["rules"] for ref in item["backendRefs"])
    gateway = documents(ROOT / "infra/agentgateway/edai2/gateway.yaml")[0]
    assert gateway["spec"]["gatewayClassName"] == "agentgateway"
    assert gateway["spec"]["listeners"][0]["port"] == 8080
    parameters = documents(ROOT / "infra/agentgateway/edai2/parameters.yaml")[0]
    assert parameters["kind"] == "AgentgatewayParameters"
    assert parameters["spec"]["service"]["spec"]["type"] == "ClusterIP"
    assert parameters["spec"]["resources"]["requests"] == {"cpu": "100m", "memory": "128Mi"}


def test_each_gateway_auth_secret_is_an_eso_projection_of_one_stored_credential() -> None:
    files = sorted((ROOT / "infra/security/external-secrets").glob("gateway-auth-*.yaml"))
    assert len(files) == 5
    projections = {}
    for path in files:
        external_secret = documents(path)[0]
        route = external_secret["metadata"]["labels"]["edai2.gateway-auth-route"]
        target = external_secret["spec"]["target"]
        assert target["name"] == SECRET_NAMES[route]
        assert target["template"]["metadata"]["labels"] == {
            "edai2.gateway-auth-route": route
        }
        outputs = target["template"]["data"]
        assert outputs == {
            route: f'{{{{ dict "key" .gatewayKey "metadata" (dict "route" "{route}") | toJson }}}}'
        }
        source = external_secret["spec"]["data"]
        assert len(source) == 1 and source[0]["secretKey"] == "gatewayKey"
        projections[route] = source[0]["remoteRef"]
    assert projections == {
        "model-route": {"key": "edai2-kagent-gateway-keys", "property": "model-api-key"},
        "retrieval-mcp": {"key": "edai2-kagent-gateway-keys", "property": "support-authorization"},
        "drift-mcp": {"key": "edai2-kagent-gateway-keys", "property": "drift-authorization"},
        "coordinator-specialist": {"key": "edai2-kagent-gateway-keys", "property": "coordinator-authorization"},
        "facade-coordinator": {"key": "edai2-facade-gateway-entry", "property": "authorization"},
    }


def test_model_configs_use_generated_private_gateway_service() -> None:
    configs = documents(ROOT / "infra/kagent/edai2/model-configs.yaml")
    gateway = "http://edai2-private-gateway.edai2.svc.cluster.local:8080"
    assert {item["metadata"]["name"]: item["spec"]["openAI"]["baseUrl"] for item in configs} == {
        "default-model-config": f"{gateway}/v1",
        "edai2-agent-experiment": f"{gateway}/v1",
        "edai2-comparison": f"{gateway}/comparison/v1",
    }


def test_agent_client_values_allow_and_use_the_generated_gateway_service() -> None:
    gateway = "edai2-private-gateway.edai2.svc.cluster.local"
    for name in ("retrieval-agent.yaml", "drift-agent.yaml", "coordinator-agent.yaml"):
        values = yaml.safe_load((ROOT / "infra/helm/edai2/values" / name).read_text(encoding="utf-8"))
        assert values["proxy"]["url"] == f"http://{gateway}:8080"
        for agent in values["sandboxAgents"]:
            assert gateway in agent["sandboxAgent"]["sandbox"]["network"]["allowedDomains"]


def test_model_servers_use_pinned_images_checked_files_and_the_model_key() -> None:
    for name in ("primary", "comparison"):
        pod = documents(OVERLAY / f"{name}.yaml")[0]["spec"]["template"]["spec"]
        init, model = pod["initContainers"][0], pod["containers"][0]
        assert (init["image"], model["image"]) == (CACHE_INIT_IMAGE, CPU_IMAGE)
        assert init["command"] == ["python", "/opt/edai2/cache-init.py", name]
        assert model["args"][:2] == ["--model", f"/models/{name}"]
        env = {item["name"]: item for item in model["env"]}
        assert env["HF_HUB_OFFLINE"]["value"] == "1"
        assert env["VLLM_API_KEY"]["valueFrom"]["secretKeyRef"] == {"name": "kagent-model-route-key", "key": "api-key"}
        assert model["readinessProbe"]["httpGet"] == {"path": "/health", "port": 8000}
        assert model["volumeMounts"] == [{"name": "model-cache", "mountPath": "/models", "readOnly": True}]
        assert pod["volumes"][0] == {"name": "model-cache", "emptyDir": {"sizeLimit": "8Gi"}}
