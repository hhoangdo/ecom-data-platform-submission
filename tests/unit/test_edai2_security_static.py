from __future__ import annotations

import re
import subprocess
from pathlib import Path


# A quoted value assigned to a key name, not a parameter or attribute of that name.
LITERAL_KEY = re.compile(r"""(?:api|secret)_?key["']?\s*[:=]\s*f?["'][^"'\s{}$]+["']""", re.IGNORECASE)


def test_literal_key_rule_separates_values_from_names() -> None:
    for leaked in ('api_key = "sk-live-123"', "secret_key: 'abc123'", '"api_key": "abc123"', 'LLM_API_KEY="abc"'):
        assert LITERAL_KEY.search(leaked)
    for name in ("def __init__(self, api_key: str)", "self._llm_api_key = llm_api_key", 'f"Bearer {api_key}"', 'api_key=""'):
        assert not LITERAL_KEY.search(name)


def _scoped_files(root: Path) -> list[Path]:
    paths = [root / "src" / "vina_bim_shop" / "llm"]
    paths.extend([root / "configs" / "llm", root / "configs" / "gke"])
    text_suffixes = {".py", ".yaml", ".yml", ".json", ".ini"}
    return [
        path
        for directory in paths
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in text_suffixes
    ]


def test_static_contracts_reject_mutable_or_hosted_runtime_paths() -> None:
    root = Path(__file__).resolve().parents[2]
    text = "\n".join(path.read_text(encoding="utf-8") for path in _scoped_files(root)).lower()
    forbidden = [
        "api.openai.com",
        "api.anthropic.com",
        "ansible",
        "cloud build",
        "gcloud compute",
        "docker build",
        "kubectl apply",
        "helm install",
        "begin private key",
        "password:",
    ]
    assert not any(value in text for value in forbidden)
    assert not LITERAL_KEY.search(text)
    config_text = "\n".join(
        (root / directory).read_text(encoding="utf-8")
        for directory in [
            "configs/llm/models.yaml",
            "configs/llm/routing.yaml",
            "configs/gke/profiles.yaml",
            "configs/gke/cost_envelope.yaml",
        ]
    ).lower()
    assert ":latest" not in config_text
    assert "@latest" not in config_text


# A password key may only point at a variable, never hold a value.
PLAIN_PASSWORD = re.compile(r"""password["']?\s*:(?!\s*["']?(?:\$\{|\{\{))""", re.IGNORECASE)
EXTERNAL_SECRETS = "infra/security/external-secrets/"
JENKINS_VM = "infra/terraform/modules/jenkins_vm/"
ANSIBLE = "infra/ansible/"


def _infrastructure_violations(path: str, text: str) -> list[str]:
    lowered = text.lower()
    found = [
        value for value in ("cloud build", "service_account_key", "runtimeclassname", "api.openai.com", "begin private key", "langfuse-events/")
        if value in lowered
    ]
    if "google_compute_instance" in lowered and not path.startswith(JENKINS_VM):
        found.append("google_compute_instance")
    if "ansible" in lowered and not path.startswith(ANSIBLE):
        found.append("ansible")
    if LITERAL_KEY.search(text):
        found.append("literal key")
    if PLAIN_PASSWORD.search(text) if path.startswith((ANSIBLE, EXTERNAL_SECRETS)) else "password:" in lowered:
        found.append("password")
    return found


def test_infrastructure_rules_reject_bad_samples() -> None:
    vm = 'resource "google_compute_instance" "x" {}'
    assert _infrastructure_violations(JENKINS_VM + "main.tf", vm) == []
    assert _infrastructure_violations("infra/terraform/modules/gke/main.tf", vm) == ["google_compute_instance"]
    assert _infrastructure_violations(ANSIBLE + "jenkins.yml", "ansible.builtin.apt: {}") == []
    assert _infrastructure_violations(JENKINS_VM + "main.tf", "# ansible") == ["ansible"]
    assert _infrastructure_violations("infra/security/x.yaml", "ansible: {}") == ["ansible"]
    for reference in ('password: "${JENKINS_ADMIN_PASSWORD}"', 'password: "{{ value }}"'):
        assert _infrastructure_violations(ANSIBLE + "x.yaml", reference) == []
        assert _infrastructure_violations(EXTERNAL_SECRETS + "x.yaml", reference) == []
        assert _infrastructure_violations("infra/security/x.yaml", reference) == ["password"]
    for leaked in ("password: hunter2", 'admin_password: "hunter2"', '"password": "hunter2"'):
        assert _infrastructure_violations(ANSIBLE + "x.yaml", leaked) == ["password"]
        assert _infrastructure_violations(EXTERNAL_SECRETS + "x.yaml", leaked) == ["password"]
    assert _infrastructure_violations(ANSIBLE + "x.yaml", 'api_key: "abc123"') == ["literal key"]
    assert _infrastructure_violations(JENKINS_VM + "main.tf", "google_service_account_key") == ["service_account_key"]
    assert _infrastructure_violations(ANSIBLE + "x", "-----BEGIN PRIVATE KEY-----") == ["begin private key"]


def test_topic17_iac_and_secret_contracts_are_static_and_scoped() -> None:
    root = Path(__file__).resolve().parents[2]
    terraform_root = root / "infra" / "terraform" / "edai2"
    assert all((terraform_root / name).is_file() for name in (
        "versions.tf", "providers.tf", "variables.tf", "main.tf", "outputs.tf",
        "terraform.tfvars.example", "backend.hcl.example",
    ))
    for module in ("gke", "artifact_registry", "gcs", "kms", "iam", "budget", "secrets", "jenkins_vm"):
        module_root = root / "infra" / "terraform" / "modules" / module
        assert all((module_root / name).is_file() for name in ("main.tf", "variables.tf", "outputs.tf"))

    # Operator copies are ignored by Git and hold real values, so read only repository files.
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "infra/terraform", "infra/security", "infra/ansible"],
        cwd=root, check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    sources = {path: (root / path).read_text(encoding="utf-8") for path in listed if (root / path).is_file()}
    violations = {path: found for path, text in sources.items() if (found := _infrastructure_violations(path, text))}
    assert violations == {}
    terraform = "\n".join(text for path, text in sources.items() if path.endswith(".tf"))
    for required in ("us-central1-a", "COS_CONTAINERD", "e2-highmem-4", "n2-standard-8", "Intel Ice Lake", "0.50", "0.75", "0.90", "1.00", "model-cache/", "agent-substrate/", "airflow-logs/", "backups/"):
        assert required in terraform
    assert not re.search(r"^\s*(?:spot|preemptible)\s*=", terraform, re.MULTILINE)


def test_the_chat_entry_key_and_the_agent_keys_come_from_different_entries() -> None:
    external = Path(__file__).resolve().parents[2] / "infra/security/external-secrets"
    agents = (external / "kagent-gateway-keys.yaml").read_text(encoding="utf-8")
    facade = (external / "facade-gateway-key.yaml").read_text(encoding="utf-8")
    assert "edai2-kagent-gateway-keys" in agents and "edai2-facade-gateway-entry" not in agents
    assert "edai2-facade-gateway-entry" in facade and "edai2-kagent-gateway-keys" not in facade
