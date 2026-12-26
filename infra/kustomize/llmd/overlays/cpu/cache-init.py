"""Download the named model archives from the release bucket, check them, and unpack them into /models."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import BinaryIO

MANIFEST_PATH = Path("/etc/edai2-model-cache/model_cache.json")
MODEL_ROOT = Path("/models")
TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"


def open_archive(bucket: str, name: str) -> BinaryIO:
    request = urllib.request.Request(TOKEN_URL, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(request, timeout=10) as response:
        token = json.load(response)["access_token"]
    target = urllib.parse.quote(f"model-cache/{name}.tar.zst", safe="")
    return urllib.request.urlopen(urllib.request.Request(
        f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/{target}?alt=media",
        headers={"Authorization": f"Bearer {token}"},
    ), timeout=120)


def install(bucket: str, entry: dict) -> None:
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=MODEL_ROOT) as work:
        archive, unpacked = Path(work) / "archive", Path(work) / "model"
        digest = hashlib.sha256()
        with open_archive(bucket, entry["name"]) as source, archive.open("wb") as target:
            while block := source.read(1024 * 1024):
                digest.update(block)
                target.write(block)
        if archive.stat().st_size != entry["bytes"] or digest.hexdigest() != entry["sha256"]:
            raise ValueError(f"the {entry['name']} archive does not match its recorded size and hash")
        with tarfile.open(archive, "r:zst") as files:
            files.extractall(unpacked, filter="data")
        destination = MODEL_ROOT / entry["name"]
        shutil.rmtree(destination, ignore_errors=True)
        unpacked.rename(destination)


def main(names: list[str]) -> None:
    entries = {entry["name"]: entry for entry in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["objects"]}
    for name in names:
        if name not in entries:
            raise ValueError(f"{name} is not in the manifest")
        install(os.environ["MODEL_CACHE_BUCKET"], entries[name])
        print(f"{name}: ready at revision {entries[name]['revision']}", flush=True)
    # The evidence script reads this record from the running pod and compares it with the repository.
    (MODEL_ROOT / ".edai2-cache-provenance.json").write_text(json.dumps({
        "schema_version": 1,
        "manifest_file_sha256": hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest(),
        "init_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "objects": [{key: entries[name][key] for key in ("name", "bytes", "sha256", "revision")} for name in names],
    }), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
