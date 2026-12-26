from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
VALUES = ROOT / "infra/helm/edai2/values/postgres.yaml"
BOOTSTRAP = ROOT / "infra/postgres/edai2/bootstrap-platform-databases.sh"
KUSTOMIZATION = ROOT / "infra/postgres/edai2/kustomization.yaml"


def test_postgres_primary_mounts_readonly_bootstrap_and_registry_sources():
    values = yaml.safe_load(VALUES.read_text(encoding="utf-8"))
    assert values["auth"]["existingSecret"] == "postgres"
    assert values["primary"]["persistence"]["size"] == "16Gi"
    assert values["primary"]["service"]["type"] == "ClusterIP"

    volumes = {volume["name"]: volume for volume in values["primary"]["extraVolumes"]}
    mounts = {mount["name"]: mount for mount in values["primary"]["extraVolumeMounts"]}
    assert volumes["topic24-bootstrap-script"]["configMap"] == {
        "name": "edai2-platform-db-bootstrap",
        "defaultMode": 365,
        "items": [{"key": "script", "path": "script"}],
    }
    assert mounts["topic24-bootstrap-script"]["mountPath"] == "/run/topic24/bootstrap"
    assert mounts["topic24-bootstrap-script"]["readOnly"] is True
    assert volumes["topic24-registry-api-token"]["secret"] == {
        "secretName": "agentregistry",
        "defaultMode": 288,
        "items": [{"key": "api-token", "path": "api-token"}],
    }
    assert mounts["topic24-registry-api-token"]["mountPath"] == "/run/topic24/registry"
    assert mounts["topic24-registry-api-token"]["readOnly"] is True
    for name, secret, folder in (("topic24-kagent-password", "kagent-postgres", "kagent"),
                                 ("topic24-edai2-app-password", "edai2-postgres-app", "edai2-app")):
        assert volumes[name]["secret"] == {"secretName": secret, "defaultMode": 288,
                                           "items": [{"key": "password", "path": "password"}]}
        assert mounts[name] == {"name": name, "mountPath": f"/run/topic24/{folder}", "readOnly": True}
    assert volumes["topic24-migrations"]["configMap"] == {"name": "edai2-rag-migrations"}
    assert mounts["topic24-migrations"]["mountPath"] == "/run/topic24/migrations"
    assert mounts["topic24-migrations"]["readOnly"] is True


def test_mounted_passwords_match_the_external_secret_keys():
    folder = ROOT / "infra/security/external-secrets"
    for file_name, secret in (("kagent-postgres.yaml", "kagent-postgres"), ("postgres-app.yaml", "edai2-postgres-app")):
        source = next(item for item in yaml.safe_load_all((folder / file_name).read_text(encoding="utf-8"))
                      if item["metadata"]["namespace"] == "edai2")
        target = source["spec"]["target"]
        keys = target["template"]["data"] if "template" in target else {item["secretKey"] for item in source["spec"]["data"]}
        assert target["name"] == secret
        assert "password" in keys


def test_bootstrap_configmap_generator_uses_checked_in_script():
    kustomization = yaml.safe_load(KUSTOMIZATION.read_text(encoding="utf-8"))
    generator = next(item for item in kustomization["configMapGenerator"]
                     if item["name"] == "edai2-platform-db-bootstrap")
    assert generator["files"] == ["script=bootstrap-platform-databases.sh"]
    assert (KUSTOMIZATION.parent / "bootstrap-platform-databases.sh").is_file()


def test_every_migration_is_mounted_and_applied_in_order():
    migrations = sorted(path.name for path in KUSTOMIZATION.parent.glob("0*.sql"))
    kustomization = yaml.safe_load(KUSTOMIZATION.read_text(encoding="utf-8"))
    generator = next(item for item in kustomization["configMapGenerator"] if item["name"] == "edai2-rag-migrations")
    assert generator["files"] == migrations
    script = BOOTSTRAP.read_text(encoding="utf-8")
    assert f"for name in {' '.join(migrations)}; do" in script
    # The file and its record commit together, so a second run skips it.
    assert '--single-transaction -f "$migrations_dir/$name"' in script
    assert "INSERT INTO edai2_applied_migration" in script
    assert "CREATE EXTENSION IF NOT EXISTS vector" in script


def test_bootstrap_keeps_credentials_out_of_command_arguments_and_output():
    script = BOOTSTRAP.read_text(encoding="utf-8")
    assert script.index("for required_tool in") < script.index("admin_password=")
    assert "for required_tool in psql od tr mktemp cat rm; do" in script
    for path in ("/run/topic24/registry/api-token", "/run/topic24/kagent/password", "/run/topic24/edai2-app/password"):
        assert path in script
    assert 'PGPASSWORD="$admin_password" psql "$@"' in script
    assert "export PGHOST=" in script and "unset PGPASSWORD" in script
    assert 'PGPASSWORD="$password" psql' in script
    assert "CREATE ROLE" in script and "IF NOT EXISTS (SELECT FROM pg_roles" in script
    assert "ALTER ROLE" not in script and "DROP ROLE" not in script
    assert "agentregistry:agentregistry|kagent:kagent|edai2_rag:edai2_rag) ;;" in script
    assert "database owner check failed" in script
    assert "existing role password check failed" in script
    assert "-v password=" not in script
    assert "set +x" in script
    printed = [line for line in script.splitlines() if "printf" in line and "read_password" not in line]
    assert not [line for line in printed if "_password" in line], "no message may contain a password"
    assert "vault" not in script.lower() and "curl" not in script
