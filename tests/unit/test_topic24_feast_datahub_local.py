"""Topic 24 LOCAL datahub platform wiring (client-side only).

DataHub 1.1.6: the chart defaults target `prerequisites-mysql/kafka`
(separate release NOT installed) + bundled-ES-style search. Wired here via
REAL keys (all in `helm show values datahub/datahub --version 1.1.6`):
- global.sql.datasource.{host,port,url,driver,database,username.secretRef/
  secretKey,password.secretRef/secretKey}: GMS deployment renders
  EBEAN_DATASOURCE_* with secretKeyRef when username/password are maps
  (subcharts/datahub-gms/templates/deployment.yaml EBEAN blocks) + the
  commented `## Use below for usage of PostgreSQL` block documents
  `jdbc:postgresql://...` + `org.postgresql.Driver`.
- global.kafka.bootstrap.server -> KAFKA_BOOTSTRAP_SERVER (same deployment).
- global.elasticsearch.host/port -> ELASTICSEARCH_HOST/PORT (same).
- datahub-gms.service.type + datahub-frontend.service.type = ClusterIP:
  both subcharts default LoadBalancer (subcharts/*/values.yaml
  `service.type: LoadBalancer`); private core forbids it.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from edai2_charts import render_chart

ROOT = Path(__file__).resolve().parents[2]
DATAHUB_VALUES = ROOT / "infra/helm/edai2/values/datahub.yaml"
POSTGRES_ES = ROOT / "infra/security/external-secrets/postgres.yaml"

DATAHUB_RELEASE = "datahub"

# Real top-level keys per `helm show values` (see module docstring).
DATAHUB_ALLOWED_TOP = {
    "datahub-gms",
    "datahub-frontend",
    "acryl-datahub-actions",
    "datahub-mae-consumer",
    "datahub-mce-consumer",
    "datahub-ingestion-cron",
    "elasticsearchSetupJob",
    "kafkaSetupJob",
    "mysqlSetupJob",
    "postgresqlSetupJob",
    "datahubUpgrade",
    "datahubSystemUpdate",
    "datahubSystemCronHourly",
    "global",
}

PLATFORM_POSTGRES_HOST = "postgres-postgresql.edai2"
PLATFORM_POSTGRES_PORT = "5432"
PLATFORM_POSTGRES_URL = "jdbc:postgresql://postgres-postgresql.edai2:5432/datahub"
PLATFORM_POSTGRES_DRIVER = "org.postgresql.Driver"
PLATFORM_POSTGRES_DB = "datahub"
POSTGRES_SECRET = "postgres"

PLATFORM_KAFKA_SERVER = "redpanda.edai2:9093"

PLATFORM_ES_HOST = "opensearch-cluster-master.edai2"
PLATFORM_ES_PORT = "9200"



def _load(path: Path) -> dict:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict), f"{path.name} must parse as a dict"
    return loaded


def _docs(manifest: str) -> list[dict]:
    return [d for d in yaml.safe_load_all(manifest) if isinstance(d, dict)]


def _walk_literals(node: object, path: str, violations: list[str]) -> None:
    if isinstance(node, dict):
        for key, val in node.items():
            lkey = str(key).lower()
            # ${ENV} placeholders are secret REFS (Spring resolves from env
            # secretKeyRef), NOT literals. Allowlist them.
            is_placeholder = isinstance(val, str) and re.fullmatch(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}", val) is not None
            if lkey in {"password", "pass", "passwd"} and isinstance(val, str) and val:
                if not is_placeholder:
                    violations.append(f"{path}.{key}={val!r}")
            elif "password" in lkey and lkey not in {"secretkey", "secretkeys", "secretref"}:
                if isinstance(val, str) and val and val not in {"password"} and not is_placeholder:
                    violations.append(f"{path}.{key}={val!r}")
            if key == "value" and isinstance(val, str) and "://" in val and "@" in val:
                userinfo = val.split("://", 1)[1].split("@", 1)[0]
                if ":" in userinfo and not re.fullmatch(r"[^:]+:\$\([A-Za-z_][A-Za-z0-9_]*\)", userinfo):
                    violations.append(f"{path}.{key} carries password userinfo: {val!r}")
            _walk_literals(val, f"{path}.{key}", violations)
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            _walk_literals(item, f"{path}[{idx}]", violations)


# --- datahub values shape ---


def test_datahub_values_top_level_keys_real() -> None:
    values = _load(DATAHUB_VALUES)
    unknown = set(values) - DATAHUB_ALLOWED_TOP
    assert not unknown, f"datahub unknown top-level keys: {sorted(unknown)}"


def test_datahub_values_has_no_stub_keys() -> None:
    values = _load(DATAHUB_VALUES)
    assert "existingSecret" not in values, "chart has no top-level `existingSecret` (stub key)"
    assert "opensearch" not in values, "chart has no top-level `opensearch` (stub key)"


def test_datahub_values_services_clusterip() -> None:
    values = _load(DATAHUB_VALUES)
    assert ((values.get("datahub-gms") or {}).get("service") or {}).get("type") == "ClusterIP"
    assert ((values.get("datahub-frontend") or {}).get("service") or {}).get("type") == "ClusterIP"


def test_datahub_sql_wired_to_platform_postgres() -> None:
    values = _load(DATAHUB_VALUES)
    ds = ((((values.get("global") or {}).get("sql") or {}).get("datasource")) or {})
    assert ds.get("host") == f"{PLATFORM_POSTGRES_HOST}:{PLATFORM_POSTGRES_PORT}"
    assert str(ds.get("port")) == PLATFORM_POSTGRES_PORT
    assert ds.get("url") == PLATFORM_POSTGRES_URL
    assert ds.get("driver") == PLATFORM_POSTGRES_DRIVER
    assert ds.get("database") == PLATFORM_POSTGRES_DB
    assert (ds.get("username") or {}).get("secretRef") == POSTGRES_SECRET
    assert (ds.get("username") or {}).get("secretKey") == "username"
    assert (ds.get("password") or {}).get("secretRef") == POSTGRES_SECRET
    assert (ds.get("password") or {}).get("secretKey") == "password"


def test_datahub_kafka_wired_to_redpanda() -> None:
    values = _load(DATAHUB_VALUES)
    server = ((((values.get("global") or {}).get("kafka") or {}).get("bootstrap")) or {}).get("server")
    assert server == PLATFORM_KAFKA_SERVER


def test_datahub_search_wired_to_platform_opensearch() -> None:
    values = _load(DATAHUB_VALUES)
    es = ((values.get("global") or {}).get("elasticsearch")) or {}
    assert es.get("host") == PLATFORM_ES_HOST
    assert str(es.get("port")) == PLATFORM_ES_PORT


def test_datahub_secret_refs_match_postgres_externalsecret() -> None:
    manifest = yaml.safe_load(POSTGRES_ES.read_text(encoding="utf-8"))
    spec = manifest.get("spec") or {}
    assert (spec.get("target") or {}).get("name") == POSTGRES_SECRET
    synced = {e.get("secretKey") for e in spec.get("data") or [] if isinstance(e, dict)}
    assert {"username", "password", "database"} <= synced
    values = _load(DATAHUB_VALUES)
    ds = ((((values.get("global") or {}).get("sql") or {}).get("datasource")) or {})
    for field in ("username", "password"):
        ref = ds.get(field) or {}
        assert ref.get("secretRef") == (spec.get("target") or {}).get("name")
        assert ref.get("secretKey") in synced


def test_datahub_values_contains_no_literal_credential() -> None:
    violations: list[str] = []
    _walk_literals(_load(DATAHUB_VALUES), "$", violations)
    # JDBC URL userinfo check is covered by walker; also forbid password-looking values.
    assert not violations, f"literal credential in datahub.yaml: {violations}"
    dumped = yaml.safe_dump(_load(DATAHUB_VALUES))
    assert "prerequisites-mysql" not in dumped
    assert "prerequisites-kafka" not in dumped
    assert "mysql-secrets" not in dumped


# --- datahub render proofs ---


def test_datahub_render_exit_zero() -> None:
    assert isinstance(render_chart(DATAHUB_RELEASE), str)


def test_datahub_render_env_wired_no_prerequisites() -> None:
    manifest = render_chart(DATAHUB_RELEASE)
    assert "prerequisites-mysql" not in manifest
    assert "prerequisites-kafka" not in manifest
    assert PLATFORM_POSTGRES_URL in manifest
    assert PLATFORM_KAFKA_SERVER in manifest
    assert PLATFORM_ES_HOST in manifest
    docs = _docs(manifest)
    found_sql = found_kafka = found_es = False
    for doc in docs:
        if doc.get("kind") not in ("Deployment", "Job", "CronJob"):
            continue
        spec = (doc.get("spec") or {}).get("template", {}).get("spec", {})
        if not spec.get("containers"):
            continue
        for container in spec.get("containers", []):
            by_name = {e.get("name"): e for e in (container.get("env") or []) if isinstance(e, dict)}
            if "EBEAN_DATASOURCE_URL" in by_name:
                assert by_name["EBEAN_DATASOURCE_URL"].get("value") == PLATFORM_POSTGRES_URL
                pw = by_name.get("EBEAN_DATASOURCE_PASSWORD") or {}
                ref = (pw.get("valueFrom") or {}).get("secretKeyRef") or {}
                assert ref.get("name") == POSTGRES_SECRET and ref.get("key") == "password"
                found_sql = True
            if "KAFKA_BOOTSTRAP_SERVER" in by_name:
                assert by_name["KAFKA_BOOTSTRAP_SERVER"].get("value") == PLATFORM_KAFKA_SERVER
                found_kafka = True
            if "ELASTICSEARCH_HOST" in by_name:
                assert by_name["ELASTICSEARCH_HOST"].get("value") == PLATFORM_ES_HOST
                found_es = True
    assert found_sql and found_kafka and found_es, "expected SQL/Kafka/ES env in workloads"


def test_datahub_render_services_private_only() -> None:
    docs = _docs(render_chart(DATAHUB_RELEASE))
    services = [d for d in docs if d.get("kind") == "Service"]
    assert services, "expected Services in datahub render"
    for svc in services:
        name = str((svc.get("metadata") or {}).get("name"))
        spec = svc.get("spec") or {}
        assert spec.get("type") == "ClusterIP", f"Service {name} must stay ClusterIP, got {spec.get('type')}"
        assert not spec.get("externalIPs")


def test_datahub_render_single_replica() -> None:
    docs = _docs(render_chart(DATAHUB_RELEASE))
    for doc in docs:
        if doc.get("kind") == "Deployment":
            name = str((doc.get("metadata") or {}).get("name"))
            assert (doc.get("spec") or {}).get("replicas") == 1, f"Deployment {name} single-replica"
