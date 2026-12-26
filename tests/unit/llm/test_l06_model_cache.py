"""The model archives: packed once, checked before use, unpacked safely."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / "infra/kustomize/llmd/overlays/cpu"


def _cache_init():
    spec = importlib.util.spec_from_file_location("cache_init", OVERLAY / "cache-init.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Serve plain tar files, because this Python has no zstd support."""

    module = _cache_init()
    real_open = tarfile.open
    monkeypatch.setattr(module.tarfile, "open", lambda name, mode: real_open(name, mode.removesuffix("zst")))
    monkeypatch.setattr(module, "MODEL_ROOT", tmp_path / "models")
    monkeypatch.setattr(module, "MANIFEST_PATH", tmp_path / "model_cache.json")
    monkeypatch.setenv("MODEL_CACHE_BUCKET", "bucket")
    served = {}
    monkeypatch.setattr(module, "open_archive", lambda bucket, name: io.BytesIO(served[name]))

    def publish(name: str, *members: tarfile.TarInfo, **changes: object) -> None:
        buffer = io.BytesIO()
        with real_open(fileobj=buffer, mode="w") as archive:
            for member in members:
                archive.addfile(member, io.BytesIO(b"x" * member.size))
        served[name] = buffer.getvalue()
        entry = {"name": name, "revision": "r1", "bytes": len(served[name]),
                 "sha256": hashlib.sha256(served[name]).hexdigest(), **changes}
        module.MANIFEST_PATH.write_text(json.dumps({"objects": [entry]}))

    module.publish = publish
    return module


def _file(name: str) -> tarfile.TarInfo:
    member = tarfile.TarInfo(name)
    member.size = 3
    return member


def test_a_matching_archive_replaces_the_old_model(cache) -> None:
    old = cache.MODEL_ROOT / "primary"
    old.mkdir(parents=True)
    (old / "old.bin").touch()
    cache.publish("primary", _file("config.json"))

    cache.main(["primary"])

    assert [path.name for path in old.iterdir()] == ["config.json"]


@pytest.mark.parametrize("change", [{"sha256": "0" * 64}, {"bytes": 1}])
def test_an_archive_that_differs_from_its_record_is_not_unpacked(cache, change) -> None:
    cache.publish("primary", _file("config.json"), **change)

    with pytest.raises(ValueError, match="does not match"):
        cache.main(["primary"])

    assert not (cache.MODEL_ROOT / "primary").exists()


def test_an_archive_cannot_write_outside_its_model(cache, tmp_path: Path) -> None:
    cache.publish("primary", _file("../escaped.txt"))

    with pytest.raises(tarfile.OutsideDestinationError):
        cache.main(["primary"])

    assert not list(tmp_path.rglob("escaped.txt"))


def test_an_unknown_model_is_refused(cache) -> None:
    cache.publish("primary", _file("config.json"))

    with pytest.raises(ValueError, match="not in the manifest"):
        cache.main(["other"])


def test_the_manifest_matches_the_pinned_models() -> None:
    manifest = json.loads((OVERLAY / "model-cache-manifest.json").read_text(encoding="utf-8"))
    models = yaml.safe_load((ROOT / "configs/llm/models.yaml").read_text(encoding="utf-8"))["models"]

    assert {item["name"]: item["revision"] for item in manifest["objects"]} == {
        **{name: model["hub_revision"] for name, model in models.items()},
        "section03": "3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53",
    }
    for item in manifest["objects"]:
        assert item["bytes"] > 0 and len(set(item["sha256"])) > 4


def test_the_pod_records_what_it_unpacked(cache, capsys) -> None:
    """The evidence script compares this record with the repository. It reads it from the running model pod."""
    cache.publish("primary", _file("config.json"))
    cache.main(["primary"])

    record = json.loads((cache.MODEL_ROOT / ".edai2-cache-provenance.json").read_text(encoding="utf-8"))
    entry = json.loads(cache.MANIFEST_PATH.read_text(encoding="utf-8"))["objects"][0]
    assert record == {
        "schema_version": 1,
        "manifest_file_sha256": hashlib.sha256(cache.MANIFEST_PATH.read_bytes()).hexdigest(),
        "init_script_sha256": hashlib.sha256((OVERLAY / "cache-init.py").read_bytes()).hexdigest(),
        "objects": [{key: entry[key] for key in ("name", "bytes", "sha256", "revision")}],
    }
