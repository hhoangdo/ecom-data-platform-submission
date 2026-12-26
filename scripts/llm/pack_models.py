"""Pack the pinned models and the Section 03 bundle into the archives that the cluster downloads, and record their hashes.

It needs Python 3.14 for zstd. Run it in the same image that unpacks the archives:
  docker run --rm -v <models>:/in:ro -v <output>:/out -v <repository>:/repo python:3.14.8-slim-trixie \
    sh -c "pip install pyyaml && python /repo/scripts/llm/pack_models.py"
/in holds one folder per model name, and section03. The embedding folder holds snapshot/ and model-sha256.json.
"""

from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "infra/kustomize/llmd/overlays/cpu/model-cache-manifest.json"


def _plain(member: tarfile.TarInfo) -> tarfile.TarInfo:
    """Drop owner and time, so the same files always give the same archive."""

    member.uid = member.gid = member.mtime = 0
    member.uname = member.gname = ""
    member.mode = 0o755 if member.isdir() else 0o644
    return member


def pack(source: Path, archive: Path) -> dict[str, object]:
    with tarfile.open(archive, "w:zst") as target:
        for path in sorted(source.rglob("*")):
            name = path.relative_to(source)
            if name.parts[0] != ".cache":
                target.add(path, name.as_posix(), recursive=False, filter=_plain)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"bytes": archive.stat().st_size, "sha256": digest}


def main() -> None:
    models = yaml.safe_load((ROOT / "configs/llm/models.yaml").read_text(encoding="utf-8"))["models"]
    revisions = {name: model["hub_revision"] for name, model in models.items()}
    bundle = Path("/in/section03/section03_manifest.json").read_bytes()
    revisions["section03"] = hashlib.sha256(bundle).hexdigest()
    objects = [
        {"name": name, "revision": revision, **pack(Path("/in") / name, Path("/out") / f"{name}.tar.zst")}
        for name, revision in revisions.items()
    ]
    MANIFEST.write_text(json.dumps({"objects": objects}, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
