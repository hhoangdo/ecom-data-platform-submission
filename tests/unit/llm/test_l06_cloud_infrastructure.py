"""Offline contracts for the L06 Terraform and Ansible files."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]
TERRAFORM = ROOT / "infra/terraform"
ANSIBLE = ROOT / "infra/ansible"
SECRET_IDS = {
    "edai2-platform-agentregistry", "edai2-platform-airflow", "edai2-platform-datahub",
    "edai2-platform-grafana", "edai2-platform-kagent", "edai2-platform-opensearch",
    "edai2-platform-postgres", "edai2-platform-postgres-app", "edai2-platform-redpanda",
    "edai2-platform-valkey", "edai2-ingress-chat-basic-auth", "edai2-facade-gateway-entry",
    "edai2-kagent-gateway-keys", "edai2-jenkins-controller",
}


def _tf(path: str) -> str:
    return (TERRAFORM / path).read_text(encoding="utf-8")


def _block(text: str, kind: str, name: str) -> str:
    """Return one top-level block. terraform fmt puts its closing brace in column 0."""
    match = re.search(rf'^resource "{kind}" "{name}" {{\n(.*?)^}}', text, re.MULTILINE | re.DOTALL)
    assert match, f"missing {kind}.{name}"
    return match.group(1)


def _all_tf() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in TERRAFORM.rglob("*.tf") if ".terraform" not in path.parts)


def _role(path: str):
    return yaml.safe_load((ANSIBLE / "roles" / path).read_text(encoding="utf-8"))


def test_cluster_has_two_regular_pools_that_scale_to_zero() -> None:
    text = _tf("modules/gke/main.tf")
    assert re.findall(r'^resource "google_container_node_pool" "(\w+)"', text, re.MULTILINE) == ["tools", "agents"]
    assert not re.search(r"\b(spot|preemptible)\b", text, re.IGNORECASE)
    for pool in ("tools", "agents"):
        block = _block(text, "google_container_node_pool", pool)
        assert f'"edai2.pool" = "{pool}"' in block
        assert re.search(r"min_node_count\s*=\s*0\b", block)
        assert re.search(rf"max_node_count\s*=\s*var\.{pool}_max_nodes", block)
        assert re.search(rf"machine_type\s*=\s*var\.{pool}_machine_type", block)
        # A plain node_count would shrink a running pool on every later apply.
        assert not re.search(r"^\s*node_count\s*=", block, re.MULTILINE)
    assert "min_cpu_platform" not in _block(text, "google_container_node_pool", "tools")
    assert "var.agents_min_cpu_platform" in _block(text, "google_container_node_pool", "agents")
    assert "workload_identity_config" in text


def test_only_the_agents_pool_refuses_other_work() -> None:
    text = _tf("modules/gke/main.tf")
    agents = _block(text, "google_container_node_pool", "agents")
    assert re.search(r'taint {\s*key\s*=\s*"edai2.pool"\s*value\s*=\s*"agents"\s*effect\s*=\s*"NO_SCHEDULE"', agents)
    assert "taint" not in _block(text, "google_container_node_pool", "tools")


def test_the_cluster_enforces_network_rules() -> None:
    assert re.search(r'datapath_provider\s*=\s*"ADVANCED_DATAPATH"', _tf("modules/gke/main.tf"))


def test_pool_machine_families_are_validated() -> None:
    variables = _tf("edai2/variables.tf")
    assert 'startswith(var.tools_machine_type, "e2-")' in variables
    assert 'startswith(var.agents_machine_type, "n2-")' in variables


def test_ingress_address_is_regional_external_and_exported() -> None:
    block = _block(_tf("edai2/main.tf"), "google_compute_address", "ingress")
    assert re.search(r'address_type\s*=\s*"EXTERNAL"', block)
    assert "var.region" in block
    assert 'output "ingress_address"' in _tf("edai2/outputs.tf")


def test_secret_entries_are_exact_and_have_no_values() -> None:
    text = _tf("modules/secrets/main.tf")
    assert set(re.findall(r'"(edai2-[a-z-]+)"', text)) == SECRET_IDS
    everything = _all_tf()
    assert "google_secret_manager_secret_version" not in everything
    assert "secret_data" not in everything


def test_secret_readers_are_bound_per_entry() -> None:
    text = _tf("modules/secrets/main.tf")
    cluster = _block(text, "google_secret_manager_secret_iam_member", "external_secrets")
    assert "for_each" in cluster
    assert "/subject/ns/external-secrets/sa/external-secrets" in cluster
    jenkins = _block(text, "google_secret_manager_secret_iam_member", "jenkins")
    assert '["edai2-jenkins-controller"]' in jenkins
    assert "for_each" not in jenkins
    project_roles = set(re.findall(r'^resource "google_project_iam_member".*?role\s*=\s*"([^"]+)"', _all_tf(), re.MULTILINE | re.DOTALL))
    assert project_roles == {"roles/container.clusterViewer"}


def test_jenkins_pushes_per_repository() -> None:
    block = _block(_tf("modules/artifact_registry/main.tf"), "google_artifact_registry_repository_iam_member", "writer")
    assert "for_each   = google_artifact_registry_repository.images" in block
    assert '"roles/artifactregistry.writer"' in block


def test_jenkins_vm_is_private_and_reached_through_iap() -> None:
    text = _tf("modules/jenkins_vm/main.tf")
    vm = _block(text, "google_compute_instance", "jenkins")
    assert "access_config" not in vm
    assert re.search(r'enable-oslogin\s*=\s*"TRUE"', vm)
    for setting in ("enable_secure_boot", "enable_vtpm", "enable_integrity_monitoring", "allow_stopping_for_update"):
        assert re.search(rf"{setting}\s*=\s*true", vm)
    assert "attached_disk" in vm and "google_compute_disk.data" in vm
    assert re.findall(r'^resource "google_compute_firewall" "(\w+)"', text, re.MULTILINE) == ["iap_ssh"]
    firewall = _block(text, "google_compute_firewall", "iap_ssh")
    assert re.search(r'source_ranges\s*=\s*\["35\.235\.240\.0/20"\]', firewall)
    assert re.search(r'ports\s*=\s*\["22"\]', firewall)
    assert re.search(r"auto_create_subnetworks\s*=\s*false", text)
    assert 'resource "google_compute_router_nat"' in text


def test_vault_and_langfuse_leftovers_are_gone() -> None:
    text = _all_tf().lower()
    assert "vault" not in text
    assert "langfuse" not in text
    # The bucket still uses the key, so the KMS module stays.
    assert "default_kms_key_name" in text


@pytest.mark.parametrize("path", [
    "infra/terraform/edai2/backend.hcl", "infra/terraform/edai2/terraform.tfvars",
    "infra/terraform/edai2/.terraform/x", "infra/terraform/edai2/topic22.tfplan",
    "infra/ansible/inventory.yml", "infra/ansible/group_vars/all/operator.yml",
])
def test_operator_files_are_ignored(path: str) -> None:
    assert subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode == 0


@pytest.mark.parametrize("path", [
    "infra/terraform/edai2/backend.hcl.example", "infra/ansible/inventory.example.yml",
    "infra/ansible/group_vars/all/main.yml", "infra/ansible/group_vars/all/operator.yml.example",
])
def test_examples_are_tracked_and_hold_placeholders(path: str) -> None:
    assert subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode == 1
    text = (ROOT / path).read_text(encoding="utf-8")
    assert "@" not in text
    assert path.endswith("main.yml") or "replace-with-" in text


def test_playbook_runs_the_three_roles_through_iap() -> None:
    play = yaml.safe_load((ANSIBLE / "jenkins.yml").read_text(encoding="utf-8"))[0]
    assert play["roles"] == ["docker", "jenkins", "jenkins_jobs"]
    assert "start-iap-tunnel" in (ANSIBLE / "inventory.example.yml").read_text(encoding="utf-8")


def test_jenkins_listens_on_localhost_with_one_executor() -> None:
    unit = (ANSIBLE / "roles/jenkins/templates/override.conf.j2").read_text(encoding="utf-8")
    assert 'Environment="JENKINS_LISTEN_ADDRESS=127.0.0.1"' in unit
    casc = yaml.safe_load((ANSIBLE / "roles/jenkins/files/jenkins.yaml").read_text(encoding="utf-8"))["jenkins"]
    assert casc["numExecutors"] == 1
    assert casc["slaveAgentPort"] == -1
    assert casc["authorizationStrategy"]["loggedInUsersCanDoAnything"]["allowAnonymousRead"] is False
    user = casc["securityRealm"]["local"]["users"][0]
    assert user == {"id": "${JENKINS_ADMIN_ID}", "password": "${JENKINS_ADMIN_PASSWORD}"}


def test_admin_login_stays_in_memory_and_out_of_logs() -> None:
    script = (ANSIBLE / "roles/jenkins/templates/fetch-admin.sh.j2").read_text(encoding="utf-8")
    assert "gcloud secrets versions access latest" in script
    assert "/run/jenkins-admin" in script
    tasks = _role("jenkins/tasks/main.yml")
    readers = [task for task in tasks if "secrets versions access" in json.dumps(task)]
    assert readers
    assert all(task["no_log"] is True for task in readers)


def test_downloads_and_plugins_are_pinned() -> None:
    for path in ("docker/tasks/main.yml", "jenkins/tasks/main.yml", "jenkins/tasks/tools.yml"):
        for task in _role(path):
            if "ansible.builtin.get_url" in task:
                assert "checksum" in task["ansible.builtin.get_url"], task["name"]
            if "ansible.builtin.apt" in task:
                assert task["ansible.builtin.apt"].get("state") != "latest"
    plugins = (ANSIBLE / "roles/jenkins/files/plugins.txt").read_text(encoding="utf-8").split()
    assert all(re.fullmatch(r"[a-z0-9-]+:[\w.-]+", plugin) and not plugin.endswith(":latest") for plugin in plugins)
    assert {"configuration-as-code", "job-dsl", "workflow-aggregator", "git"} <= {plugin.split(":")[0] for plugin in plugins}


def test_jobs_come_from_the_repository_list() -> None:
    template = (ANSIBLE / "roles/jenkins_jobs/templates/jobs.yaml.j2").read_text(encoding="utf-8")
    assert "jenkins_jobs_catalog.jobs" in template
    assert "edai2-" not in template
    assert "ci/jenkins/jobs.yaml" in json.dumps(_role("jenkins_jobs/defaults/main.yml"))
    assert len(yaml.safe_load((ROOT / "ci/jenkins/jobs.yaml").read_text(encoding="utf-8"))["jobs"]) == 6


@pytest.mark.skipif(shutil.which("terraform") is None, reason="terraform is not installed")
def test_terraform_files_are_formatted() -> None:
    result = subprocess.run(["terraform", "fmt", "-check", "-recursive", str(TERRAFORM)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout
