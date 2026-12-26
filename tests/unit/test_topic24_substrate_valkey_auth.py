from pathlib import Path

import yaml

from edai2_charts import render_chart


ROOT = Path(__file__).resolve().parents[2]


def test_substrate_uses_its_own_valkey_and_jwt_logins():
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/substrate.yaml").read_text(encoding="utf-8"))
    assert values["valkey"]["enabled"] is True
    assert values["auth"]["mode"] == "jwt"
    assert values["auth"]["jwt"]["audience"] == "api.ate-system.svc"
    # The issuer names the cluster, so the release must set it.
    assert values["auth"]["jwt"]["issuer"] == ""


def test_substrate_images_are_the_unmodified_release():
    documents = [item for item in yaml.safe_load_all(render_chart("substrate")) if item]
    images = {container["image"] for item in documents if item["kind"] in ("Deployment", "DaemonSet")
              for container in item["spec"]["template"]["spec"]["containers"]}
    own = {image for image in images if "/substrate/" in image}
    assert own
    assert all(image.startswith("ghcr.io/kagent-dev/substrate/") for image in own)
    assert {item["metadata"].get("namespace") for item in documents if item["kind"] in ("Deployment", "StatefulSet", "DaemonSet")} == {"ate-system"}


def test_kagent_reads_its_database_address_from_a_mounted_secret_and_uses_the_private_gateway():
    values = yaml.safe_load((ROOT / "infra/helm/edai2/values/kagent.yaml").read_text(encoding="utf-8"))
    controller = values["controller"]
    assert {"name": "SSL_CERT_DIR", "value": "/etc/edai2-ca"} in controller["env"]
    volumes = {item["name"]: item for item in controller["volumes"]}
    mounts = {item["name"]: item for item in controller["volumeMounts"]}
    assert volumes["ateapi-ca"]["configMap"] == {"name": "kagent-ateapi-ca", "items": [{"key": "ca.crt", "path": "ca.crt"}]}
    assert mounts["ateapi-ca"]["mountPath"] == "/etc/edai2-ca"
    assert "subPath" not in mounts["ateapi-ca"]

    assert volumes["database"]["secret"]["secretName"] == "kagent-postgres"
    assert mounts["database"]["readOnly"] is True
    assert values["database"]["postgres"]["urlFile"] == mounts["database"]["mountPath"] + "/url"
    secrets = yaml.safe_load_all((ROOT / "infra/security/external-secrets/kagent-postgres.yaml").read_text(encoding="utf-8"))
    controller_secret = next(item for item in secrets if item["metadata"]["namespace"] == "kagent")
    assert "url" in controller_secret["spec"]["target"]["template"]["data"]
    assert values["proxy"]["url"] == "http://edai2-private-gateway.edai2.svc.cluster.local:8080"
