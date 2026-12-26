"""Upload the packed model archives to the release bucket, once, and record what the bucket holds.

scripts/llm/pack_models.py makes the archives and the manifest. The cluster checks the same hashes when it downloads them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[2] / "infra/kustomize/llmd/overlays/cpu/model-cache-manifest.json"


def _resolve_binary(name: str) -> str:
    """Resolve a binary via PATH (handles Windows .cmd/.exe); fail closed when missing."""
    resolved = shutil.which(name)
    if not resolved:
        raise RuntimeError(f"{name} not found on PATH; install it and retry")
    return resolved


def _run(*args: str) -> str:
    resolved = _resolve_binary(args[0])
    proc = subprocess.run([resolved, *args[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:4])} failed: {proc.stderr[-500:]}")
    return proc.stdout


def check_archive(archive: Path, entry: dict) -> None:
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if (archive.stat().st_size, digest) != (entry["bytes"], entry["sha256"]):
        raise ValueError(f"the {entry['name']} archive does not match the manifest")


def upload(archive: Path, target: str, entry: dict) -> str:
    """Create the object, or accept an existing one with the same size and hash. Return its generation."""
    failure = None
    try:
        _run("gcloud", "storage", "cp", "--if-generation-match=0", f"--custom-metadata=sha256={entry['sha256']}", str(archive), target)
    except RuntimeError as error:  # The object may exist from an earlier run. The check below decides.
        failure = error
    try:
        found = json.loads(_run("gcloud", "storage", "objects", "describe", target, "--raw", "--format=json"))
    except RuntimeError as error:
        raise failure or error
    if int(found["size"]) != entry["bytes"] or (found.get("metadata") or {}).get("sha256") != entry["sha256"]:
        raise ValueError(f"the {entry['name']} object in the bucket does not match the manifest")
    return str(found["generation"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, required=True, help="folder with <name>.tar.zst files")
    parser.add_argument("--gcs-uri", required=True, help="gs://<bucket>/model-cache/")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f"{args.output} already exists")
    manifest = MANIFEST.read_bytes()
    entries = json.loads(manifest)["objects"]
    archives = {entry["name"]: args.archives / f"{entry['name']}.tar.zst" for entry in entries}
    for entry in entries:
        check_archive(archives[entry["name"]], entry)
    objects = [{**entry, "generation": upload(archives[entry["name"]], f"{args.gcs_uri.rstrip('/')}/{entry['name']}.tar.zst", entry)}
               for entry in entries]
    payload = {"gcs_uri": args.gcs_uri, "objects": objects, "manifest_sha256": hashlib.sha256(manifest).hexdigest()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("MODEL_CACHE=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
