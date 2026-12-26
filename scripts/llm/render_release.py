"""Render one cloud release into a folder, check it, and leave it ready for scripts/gke/install_release.sh.

python scripts/llm/render_release.py --strict --inputs tmp/l06/release-inputs.json --output tmp/l06/release
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.gke.topic24_postrender import render as adapt  # noqa: E402

HELM = ROOT / "infra/helm/edai2"
CHART_CACHE = ROOT / "tmp/l06/charts"
CHART_FILES = {"postgres": "postgresql"}
NAMESPACES = {"substrate": "ate-system", "substrate-crds": "ate-system", "kagent": "kagent", "kagent-crds": "kagent",
              **{name: name for name in ("external-secrets", "cert-manager", "ingress-nginx", "keda")}}
# The C versions read the large chart outputs about ten times faster.
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
DUMPER = getattr(yaml, "CSafeDumper", yaml.SafeDumper)
# install_release.sh sends these two charts through the same adaptation.
ADAPTED = ("substrate", "agentregistry")
SERVICES = {  # Jenkins installs these. They are rendered here only for the checks.
    "edai2-retrieval-agent": ("service-agent", "retrieval-agent", ["values/retrieval-agent.yaml", "workloads/retrieval.yaml"]),
    "edai2-drift-agent": ("service-agent", "drift-agent", ["values/drift-agent.yaml", "workloads/drift.yaml"]),
    "edai2-coordinator": ("service-agent", "coordinator", ["values/coordinator-agent.yaml", "workloads/coordinator.yaml"]),
    "edai2-feast-offline-writer": ("worker", "feast-offline-writer", ["workloads/feast-offline-writer.yaml"]),
    "edai2-feast-online-writer": ("worker", "feast-online-writer", ["workloads/feast-online-writer.yaml"]),
}
MANIFESTS = {
    "namespaces": ["infra/helm/edai2/namespaces.yaml"],
    "limits": ["infra/security/topic24-capacity-defaults.yaml"],
    "external-secrets-entries": ["infra/security/external-secrets"],
    "gateway": ["infra/agentgateway/edai2"],
    "agents": ["infra/kagent/edai2/worker-pools.yaml", "infra/kagent/edai2/worker-networkpolicy.yaml", "infra/kagent/edai2/model-configs.yaml"],
    "scaling": ["infra/kagent/edai2/worker-scaling.yaml"],
    "ingress": ["infra/ingress/edai2"],
    "deploy-rights": ["infra/jenkins/edai2/deploy-rights.yaml"],
}
KUSTOMIZATIONS = {
    "observability": "infra/observability",
    "postgres-config": "infra/postgres/edai2",
    "model": "infra/kustomize/llmd/overlays/cpu",
}
# Programs in the cluster create these after they start.
CREATED_LATER: set[str] = {"Secret ingress-nginx/ingress-nginx-admission", "Secret keda/kedaorg-certs"}
INPUT_PATTERNS = {
    "project_id": r"[a-z][a-z0-9-]{4,28}[a-z0-9]",
    "region": r"[a-z]+-[a-z]+\d",
    "zone": r"[a-z]+-[a-z]+\d-[a-z]",
    "cluster_name": r"[a-z][a-z0-9-]{0,38}",
    "bucket_name": r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]",
    "ingress_address": r"[\d.]+",
    "jenkins_service_account_email": r"[a-z][a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com",
    "certificate_issuer": r"edai2-acme-(staging|production)",
}


def check_inputs(inputs: dict) -> dict:
    """Return the inputs, or name the field that is wrong."""

    if inputs.keys() != INPUT_PATTERNS.keys():
        raise ValueError(f"wrong input fields: {sorted(inputs.keys() ^ INPUT_PATTERNS.keys())}")
    for field, pattern in INPUT_PATTERNS.items():
        if not isinstance(inputs[field], str) or not re.fullmatch(pattern, inputs[field]):
            raise ValueError(f"{field} is not valid")
    if not ipaddress.ip_address(inputs["ingress_address"]).is_global:
        raise ValueError("ingress_address must be a public address")
    return inputs


def _run(*command: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=ROOT)
    if done.returncode:
        raise RuntimeError(f"{' '.join(command[:3])} failed: {done.stderr.strip()[-2000:]}")
    return done.stdout


def _documents(text: str) -> list[dict]:
    return [item for item in yaml.load_all(text, Loader=LOADER) if item]


def _write(path: Path, documents: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump_all(documents, Dumper=DUMPER, sort_keys=False, allow_unicode=True), encoding="utf-8", newline="\n")


# Charts

def _catalog() -> list[dict]:
    catalog = yaml.safe_load((HELM / "releases.yaml").read_text(encoding="utf-8"))
    return catalog["charts"] + catalog["oci_charts"]


def check_package(package: Path, entry: dict) -> None:
    if hashlib.sha256(package.read_bytes()).hexdigest() != entry["package_sha256"]:
        raise ValueError(f"the {entry['name']} chart package differs from its recorded hash")


def _package(entry: dict) -> Path:
    """Return the checked chart package. Download it when it is not in the cache."""

    chart, version = CHART_FILES.get(entry["name"], entry["name"]), entry["version"]
    CHART_CACHE.mkdir(parents=True, exist_ok=True)
    choices = [CHART_CACHE / f"{chart}-{version}.tgz", CHART_CACHE / f"{chart}-v{version}.tgz"]
    if not any(path.is_file() for path in choices):
        source = [entry["repo"]] if entry["repo"].startswith("oci://") else [chart, "--repo", entry["repo"]]
        _run("helm", "pull", *source, "--version", version, "--destination", str(CHART_CACHE))
    package = next(path for path in choices if path.is_file())
    check_package(package, entry)
    return package


def _values(name: str, inputs: dict) -> dict:
    path = HELM / f"values/{name}.yaml"
    values = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.is_file() else {}
    if name == "substrate":
        values["auth"]["jwt"]["issuer"] = (
            "https://container.googleapis.com/v1/projects/{project_id}/locations/{zone}/clusters/{cluster_name}".format(**inputs))
    if name == "ingress-nginx":
        values["controller"]["service"]["loadBalancerIP"] = inputs["ingress_address"]
    return values


def _atelet_account(inputs: dict) -> str:
    return f"edai2-coordinator@{inputs['project_id']}.iam.gserviceaccount.com"


def _render_chart(entry: dict, inputs: dict, bundle: Path) -> None:
    name = entry["name"]
    namespace = NAMESPACES.get(name, "edai2")
    package = bundle / f"charts/{name}.tgz"
    package.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_package(entry), package)
    values = bundle / f"values/{name}.yaml"
    _write(values, [_values(name, inputs)])
    documents = _documents(_run("helm", "template", name, str(package), "-n", namespace, "-f", str(values), "--include-crds"))
    if name in ADAPTED:
        documents = adapt(documents, atelet_wi_annotation=_atelet_account(inputs) if name == "substrate" else None)
    _write(bundle / f"rendered/{name}.yaml", _with_namespace(documents, namespace))


def _render_service(name: str, inputs: dict, bundle: Path) -> None:
    chart, workload, files = SERVICES[name]
    image = f"{inputs['region']}-docker.pkg.dev/{inputs['project_id']}/{name}/{name}"
    options = [option for path in files for option in ("-f", str(HELM / path))]
    text = _run("helm", "template", name, str(HELM / chart), "-n", "default", *options, "--set-string", f"image.repository={image}",
                "--set-string", "image.tag=set-by-jenkins", "--set-string", f"workload.name={workload}",
                "--set-string", f"substrate.bucketName={inputs['bucket_name']}")
    _write(bundle / f"rendered/{name}.yaml", _with_namespace(_documents(text), "edai2"))


def _with_namespace(documents: list[dict], namespace: str) -> list[dict]:
    """Helm adds the namespace at install time, so add it here for the checks."""

    for item in documents:
        if item["kind"] in ("Secret", "ConfigMap", "Service") or pod_spec(item):
            item["metadata"].setdefault("namespace", namespace)
    return documents


# Manifests

def _fill(text: str, inputs: dict) -> str:
    for token, field in (("__INGRESS_IP__", "ingress_address"), ("__ISSUER__", "certificate_issuer"),
                         ("__JENKINS_ACCOUNT__", "jenkins_service_account_email")):
        text = text.replace(token, inputs[field])
    return text


def _manifests(inputs: dict) -> Iterator[tuple[str, list[dict]]]:
    for name, sources in MANIFESTS.items():
        paths = [file for source in sources for file in
                 (sorted((ROOT / source).glob("*.yaml")) if (ROOT / source).is_dir() else [ROOT / source])]
        documents = [item for path in paths for item in _documents(_fill(path.read_text(encoding="utf-8"), inputs))]
        if name == "external-secrets-entries":
            store = next(item for item in documents if item["kind"] == "ClusterSecretStore")
            store["spec"]["provider"]["gcpsm"]["projectID"] = inputs["project_id"]
        yield name, documents
    for name, source in KUSTOMIZATIONS.items():
        documents = _documents(_run("kubectl", "kustomize", str(ROOT / source)))
        if name == "model":
            # The model archives are in this bucket. Every pod that downloads one reads its name here.
            documents.insert(0, {"apiVersion": "v1", "kind": "ConfigMap",
                                 "metadata": {"name": "edai2-release-inputs", "namespace": "edai2"},
                                 "data": {"bucket_name": inputs["bucket_name"]}})
        yield name, documents


def write_bundle(inputs: dict, bundle: Path) -> None:
    check_inputs(inputs)
    if bundle.exists() and any(bundle.iterdir()):
        raise ValueError(f"{bundle} is not empty. Use a new folder for each release")
    for name, documents in _manifests(inputs):
        _write(bundle / f"manifests/{name}.yaml", documents)
    shutil.copyfile(ROOT / "infra/kagent/edai2/workerpool-scale-patch.json", bundle / "manifests/workerpool-scale-patch.json")
    (bundle / "atelet-account.txt").write_text(_atelet_account(inputs) + "\n", encoding="utf-8", newline="\n")
    with ThreadPoolExecutor(max_workers=6) as pool:
        work = [pool.submit(_render_chart, entry, inputs, bundle) for entry in _catalog()]
        work += [pool.submit(_render_service, name, inputs, bundle) for name in SERVICES]
        for item in work:
            item.result()


def load_bundle(bundle: Path) -> dict[str, list[dict]]:
    return {path.stem: _documents(path.read_text(encoding="utf-8"))
            for folder in ("manifests", "rendered") for path in sorted((bundle / folder).glob("*.yaml"))}


# Checks

def pod_spec(item: dict) -> dict | None:
    """Return the pod part of any workload."""

    spec = item.get("spec") or {}
    if item.get("kind") == "Pod":
        return spec
    if item.get("kind") == "CronJob":
        spec = spec["jobTemplate"]["spec"]
    if item.get("kind") in ("Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"):
        return spec["template"]["spec"]
    return None


def _containers(pod: dict) -> list[dict]:
    return (pod.get("initContainers") or []) + (pod.get("containers") or [])


def _references(pod: dict) -> Iterator[tuple[str, str, str | None]]:
    """Yield the kind, name and key of each required Secret and ConfigMap."""

    volumes = [part for volume in pod.get("volumes") or []
               for part in [volume, *(volume.get("projected") or {}).get("sources", [])]]
    for volume in volumes:
        for kind, field in (("Secret", "secret"), ("ConfigMap", "configMap")):
            source = volume.get(field)
            if source and not source.get("optional"):
                yield from ((kind, source.get("secretName") or source.get("name"), item)
                            for item in [entry["key"] for entry in source.get("items") or []] or [None])
    for container in _containers(pod):
        for variable in container.get("env") or []:
            for kind, field in (("Secret", "secretKeyRef"), ("ConfigMap", "configMapKeyRef")):
                source = (variable.get("valueFrom") or {}).get(field)
                if source and not source.get("optional"):
                    yield kind, source["name"], source["key"]
        for entry in container.get("envFrom") or []:
            for kind, field in (("Secret", "secretRef"), ("ConfigMap", "configMapRef")):
                if entry.get(field) and not entry[field].get("optional"):
                    yield kind, entry[field]["name"], None


def _provided(items: list[dict]) -> dict[str, set[str]]:
    """Map each Secret and ConfigMap of the release to its keys."""

    result: dict[str, set[str]] = {}
    for item in items:
        namespace, spec = item["metadata"].get("namespace", "edai2"), item.get("spec") or {}
        if item["kind"] in ("Secret", "ConfigMap"):
            keys = {key for field in ("data", "stringData", "binaryData") for key in item.get(field) or {}}
            result.setdefault(f"{item['kind']} {namespace}/{item['metadata']['name']}", set()).update(keys)
        elif item["kind"] == "ExternalSecret":
            template = spec["target"].get("template") or {}
            keys = set(template.get("data") or {})
            if not keys or template.get("mergePolicy") == "Merge":
                keys |= {entry["secretKey"] for entry in spec["data"]}
            result[f"Secret {namespace}/{spec['target']['name']}"] = keys
        elif item["kind"] == "Certificate":
            result[f"Secret {namespace}/{spec['secretName']}"] = {"tls.crt", "tls.key", "ca.crt"}
    return result


def _image_problem(image: str) -> str | None:
    if re.search(r"@sha256:([0-9a-f])\1{63}$", image):
        return "has an invented digest"
    version = re.search(r":([^:/@]+)(@sha256:[0-9a-f]{64})?$", image)
    if "@sha256:" not in image and (not version or version[1] == "latest"):
        return "has no fixed version"
    return None


def problems(rendered: dict[str, list[dict]], inputs: dict) -> list[str]:
    """Return every reason not to install this release."""

    items = [item for documents in rendered.values() for item in documents]
    provided = _provided(items)
    entries = set(re.findall(r'^\s+"(edai2-[a-z-]+)",$', (ROOT / "infra/terraform/modules/secrets/main.tf").read_text(encoding="utf-8"), re.MULTILINE))
    found = set()
    for source, documents in rendered.items():
        for item in documents:
            namespace = item["metadata"].get("namespace", "edai2")
            label = f"{source}: {item['kind']} {item['metadata']['name']}"
            text = json.dumps(item)
            # Airflow setting names such as AIRFLOW__CORE__EXECUTOR are not placeholders.
            if token := re.search(r"(?<![A-Z])__[A-Z]+(?:_[A-Z0-9]+)*__(?![A-Z])", text):
                found.add(f"{label} still has the placeholder {token[0]}")
            for project in re.findall(r"@([a-z0-9-]+)\.iam\.gserviceaccount\.com|-docker\.pkg\.dev/([a-z0-9-]+)/|googleapis\.com/v1/projects/([a-z0-9-]+)/", text):
                if (name := next(filter(None, project))) != inputs["project_id"]:
                    found.add(f"{label} names the project {name}")
            if item["kind"] == "Service" and item["spec"].get("type") in ("LoadBalancer", "NodePort") and source != "ingress-nginx":
                found.add(f"{label} is public")
            if item["kind"] == "ExternalSecret":
                found.update(f"{label} reads {entry['remoteRef']['key']}, which Secret Manager does not have"
                             for entry in item["spec"]["data"] if entry["remoteRef"]["key"] not in entries)
            if not (pod := pod_spec(item)):
                continue
            for container in _containers(pod):
                if reason := _image_problem(container["image"]):
                    found.add(f"{label} image {container['image']} {reason}")
            for kind, name, key in _references(pod):
                target = f"{kind} {namespace}/{name}"
                if target in CREATED_LATER or name == "kube-root-ca.crt":
                    continue
                if target not in provided:
                    found.add(f"{label} needs {target}, which nothing creates")
                elif key and key not in provided[target]:
                    found.add(f"{label} fails: {target} has no key {key}")
    return sorted(found)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inputs", type=Path, default=ROOT / "configs/gke/release-inputs.example.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict", action="store_true", help="return an error when a check fails")
    args = parser.parse_args()
    inputs = json.loads(args.inputs.read_text(encoding="utf-8"))
    write_bundle(inputs, args.output)
    found = problems(load_bundle(args.output), inputs)
    report = {"charts": len(_catalog()), "services": len(SERVICES), "problems": found}
    (args.output / "check.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2))
    return 1 if args.strict and found else 0


if __name__ == "__main__":
    raise SystemExit(main())
