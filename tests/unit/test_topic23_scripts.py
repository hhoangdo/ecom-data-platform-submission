from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


def _load(name: str, relative: str):
    path = Path(__file__).resolve().parents[2] / relative
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader, f"missing module file: {relative}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_model_cache_uri_format() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    assert module.model_cache_uri("my-bucket") == "gs://my-bucket/model-cache/"
    with pytest.raises(ValueError):
        module.model_cache_uri("INVALID BUCKET")


def test_print_model_cache_uri_resolves_bucket_without_raw_leak() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    operator = {"resolved_paths": {
        "tf_data_dir": Path("x"), "gcloud_config_dir": Path("y"),
        "application_default_credentials": Path("z"),
    }}
    uri = module.print_private_model_cache_uri(
        "bundle",
        Path.cwd(),
        operator_loader=lambda *args, **kwargs: operator,
        runner=lambda argv, env: '"data-bucket-1"',
    )
    assert uri == "gs://data-bucket-1/model-cache/"


def test_resolve_authorized_principal_prefers_gcloud_account() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    seen: list[str] = []

    def fake_userinfo(url: str) -> dict:
        seen.append(url)
        return {"email": "other@example.com"}

    assert module.resolve_authorized_principal(lambda argv, env: "operator@example.com", {}, fake_userinfo) == "operator@example.com"
    assert seen == []


def test_resolve_authorized_principal_falls_back_to_userinfo() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")

    def fake_userinfo(url: str) -> dict:
        assert url == "https://openidconnect.googleapis.com/v1/userinfo"
        return {"email": "operator@example.com", "sub": "123"}

    assert module.resolve_authorized_principal(lambda argv, env: "", {}, fake_userinfo) == "operator@example.com"


def test_resolve_authorized_principal_rejects_empty_identities() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    with pytest.raises(ValueError):
        module.resolve_authorized_principal(lambda argv, env: "", {}, lambda url: {})
    with pytest.raises(ValueError):
        module.resolve_authorized_principal(lambda argv, env: "two lines\nnope", {}, lambda url: {})


def test_print_kms_key_id_returns_identifier_only() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    operator = {"resolved_paths": {
        "tf_data_dir": Path("x"), "gcloud_config_dir": Path("y"),
        "application_default_credentials": Path("z"),
    }}
    key_id = module.print_private_kms_key_id(
        "bundle",
        Path.cwd(),
        operator_loader=lambda *args, **kwargs: operator,
        runner=lambda argv, env: '"projects/p/locations/r/keyRings/k/cryptoKeys/c"',
    )
    assert key_id == "projects/p/locations/r/keyRings/k/cryptoKeys/c"


def _proof_file(directory: Path, phase: str, *, revision: str, observed_at_utc: str, ok: bool = True) -> None:
    (directory / f"topic22-backend-{phase}-proof.json").write_text(json.dumps({
        "ok": ok, "phase": phase, "backend_bucket_proof_sha256": "a" * 64,
        "observed_proof_sha256": "b" * 64, "bucket_sha256": "c" * 64,
        "prefix_sha256": "d" * 64, "project_number_sha256": "e" * 64,
        "state_object_present": phase == "initialized",
        "observed_at_utc": observed_at_utc, "revision": revision,
    }), encoding="utf-8")


def _gate_operator() -> dict:
    return {"backend_bucket_preexists": True, "backend_bucket_proof_sha256": "b" * 64}


def test_require_current_backend_proof_prefers_fresh_initialized() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    import tempfile
    from datetime import UTC, datetime
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        _proof_file(directory, "initialized", revision="0" * 40, observed_at_utc=now)
        proof = module.require_current_backend_proof(directory, _gate_operator(), directory)
        assert proof["phase"] == "initialized"


def test_require_current_backend_proof_falls_back_to_bootstrap() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        (directory / "topic22-bootstrap-proof.json").write_text(json.dumps({
            "ok": True, "phase": "bootstrap", "backend_bucket_proof_sha256": "b" * 64,
            "backend_bucket_sha256": "c" * 64, "backend_prefix_sha256": "d" * 64,
            "backend_project_number_sha256": "e" * 64, "revision": "0" * 40,
        }), encoding="utf-8")
        from datetime import UTC, datetime
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        _proof_file(directory, "bootstrap", revision="0" * 40, observed_at_utc=now)
        proof = module.require_current_backend_proof(directory, _gate_operator(), directory)
        assert proof["phase"] == "bootstrap"


def test_validate_initialized_backend_record_accepts_same_identity_new_revision() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    import tempfile
    from datetime import UTC, datetime
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        (directory / "topic22-backend-bootstrap-proof.json").write_text(json.dumps({
            "ok": True, "phase": "bootstrap", "backend_bucket_proof_sha256": "a" * 64,
            "observed_proof_sha256": "a" * 64, "bucket_sha256": "c" * 64,
            "prefix_sha256": "d" * 64, "project_number_sha256": "e" * 64,
            "observed_at_utc": "2020-01-01T00:00:00Z", "revision": "0" * 40,
        }), encoding="utf-8")
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        record = {"phase": "initialized", "bucket_sha256": "c" * 64, "prefix_sha256": "d" * 64,
                  "project_number_sha256": "e" * 64, "revision": "1" * 40, "observed_at_utc": now}
        assert module.validate_initialized_backend_record(directory, record) is record
        tampered = dict(record, bucket_sha256="f" * 64)
        with pytest.raises(ValueError):
            module.validate_initialized_backend_record(directory, tampered)


def test_private_process_environment_carries_quota_project() -> None:
    module = _load("check_budget", "scripts/gke/check_budget.py")
    from pathlib import Path as _Path
    env = module.private_process_environment(
        {"project_id": "private-project"}, _Path("d"), _Path("c"), _Path("a"))
    assert env["GOOGLE_CLOUD_QUOTA_PROJECT"] == "private-project"
    assert env["TF_DATA_DIR"] == "d"
    bare = module.private_process_environment({}, _Path("d"), _Path("c"), _Path("a"))
    assert "GOOGLE_CLOUD_QUOTA_PROJECT" not in bare


def test_manage_profile_lease_is_sole_and_owner_checked(tmp_path: Path) -> None:
    module = _load("manage_profile", "scripts/gke/manage_profile.py")
    lease = tmp_path / "lease.json"
    module.acquire_lease(lease, owner="topic23-bootstrap", profile="core", ttl_hours=2, commit_sha="a" * 40)
    with pytest.raises(ValueError):
        module.acquire_lease(lease, owner="other", profile="core", ttl_hours=2, commit_sha="a" * 40)
    with pytest.raises(ValueError):
        module.release_lease(lease, owner="other")
    module.release_lease(lease, owner="topic23-bootstrap")
    assert not lease.exists()


def test_prefetch_run_resolves_binary_to_full_path() -> None:
    module = _load("prefetch_models", "scripts/gke/prefetch_models.py")
    import shutil as _shutil
    import subprocess as _subprocess
    real_which, real_run = _shutil.which, _subprocess.run
    seen: dict = {}
    _shutil.which = lambda name: "C:\\fake\\gcloud.cmd" if name == "gcloud" else real_which(name)  # type: ignore[method-assign]

    def fake_run(argv, **kwargs):
        seen["argv"] = list(argv)
        assert argv[0] == "C:\\fake\\gcloud.cmd", f"binary not resolved: {argv[0]}"
        class _Result:
            returncode = 0
            stdout = "{}"
            stderr = ""
        return _Result()

    module.subprocess.run = fake_run
    try:
        assert module._run("gcloud", "storage", "objects", "describe", "x") == "{}"
    finally:
        _shutil.which = real_which  # type: ignore[method-assign]
        module.subprocess.run = real_run
    assert seen["argv"][1:] == ["storage", "objects", "describe", "x"]


def test_prefetch_run_raises_clear_error_when_binary_missing() -> None:
    module = _load("prefetch_models", "scripts/gke/prefetch_models.py")
    import shutil as _shutil
    real_which = _shutil.which
    _shutil.which = lambda name: None  # type: ignore[method-assign]
    try:
        with pytest.raises(RuntimeError, match="not found on PATH"):
            module._run("gcloud", "storage", "objects", "describe", "x")
    finally:
        _shutil.which = real_which  # type: ignore[method-assign]


@pytest.fixture
def prefetch(tmp_path: Path, monkeypatch):
    """Four small archives with a matching manifest, and a bucket that lives in memory."""
    module = _load("prefetch_models", "scripts/gke/prefetch_models.py")
    contents = {name: f"{name} archive".encode() for name in ("primary", "comparison", "embedding", "section03")}
    objects = [{"name": name, "revision": "a" * 40, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
               for name, data in contents.items()]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"objects": objects}), encoding="utf-8")
    monkeypatch.setattr(module, "MANIFEST", manifest)
    archives = tmp_path / "archives"
    archives.mkdir()
    for name, data in contents.items():
        (archives / f"{name}.tar.zst").write_bytes(data)
    bucket: dict[str, dict] = {}

    def gcloud(*args: str) -> str:
        if args[:3] == ("gcloud", "storage", "cp"):
            assert "--if-generation-match=0" in args
            source, target = args[-2:]
            if target in bucket:
                raise RuntimeError("precondition failed")
            digest = next(arg for arg in args if arg.startswith("--custom-metadata=")).removeprefix("--custom-metadata=sha256=")
            bucket[target] = {"size": str(Path(source).stat().st_size), "generation": str(len(bucket) + 1), "metadata": {"sha256": digest}}
            return ""
        assert args[:4] == ("gcloud", "storage", "objects", "describe")
        return json.dumps(bucket[args[4]])

    monkeypatch.setattr(module, "_run", gcloud)
    output = tmp_path / "evidence.json"
    command = ["--archives", str(archives), "--gcs-uri", "gs://b/model-cache/", "--output", str(output)]
    return module, command, archives, bucket, output


def test_prefetch_uploads_the_checked_archives_and_can_resume(prefetch, tmp_path: Path) -> None:
    module, command, _, bucket, output = prefetch
    assert module.main(command) == 0
    assert set(bucket) == {f"gs://b/model-cache/{name}.tar.zst" for name in ("primary", "comparison", "embedding", "section03")}
    first = json.loads(output.read_text(encoding="utf-8"))
    assert [item["generation"] for item in first["objects"]] == ["1", "2", "3", "4"]
    # An existing object with the same size and hash is kept.
    assert module.main([*command[:-1], str(tmp_path / "second.json")]) == 0
    assert json.loads((tmp_path / "second.json").read_text(encoding="utf-8")) == first
    with pytest.raises(FileExistsError):
        module.main(command)


def test_prefetch_uploads_nothing_when_one_archive_differs(prefetch) -> None:
    module, command, archives, bucket, output = prefetch
    (archives / "section03.tar.zst").write_bytes(b"other")
    with pytest.raises(ValueError, match="section03"):
        module.main(command)
    assert not bucket and not output.exists()


@pytest.mark.parametrize("change", [{"size": "1"}, {"metadata": {"sha256": "0" * 64}}, {"metadata": None}])
def test_prefetch_rejects_a_different_object_in_the_bucket(prefetch, change: dict) -> None:
    module, command, _, bucket, output = prefetch
    module.main(command)
    output.unlink()
    bucket["gs://b/model-cache/embedding.tar.zst"].update(change)
    with pytest.raises(ValueError, match="embedding"):
        module.main(command)
    assert not output.exists()


def _cache_evidence() -> dict:
    path = Path(__file__).resolve().parents[2] / "infra/kustomize/llmd/overlays/cpu/model-cache-manifest.json"
    objects = json.loads(path.read_text(encoding="utf-8"))["objects"]
    return {"gcs_uri": "gs://b/model-cache/", "objects": [{**item, "generation": str(index + 1)} for index, item in enumerate(objects)],
            "manifest_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def test_model_cache_evidence_must_match_the_checked_in_manifest() -> None:
    module = _load("capture_edai2_evidence", "scripts/qa/capture_edai2_evidence.py")
    module.verify_model_cache(_cache_evidence())


@pytest.mark.parametrize("change", [
    lambda item: item.update(service_account_key="x"),
    lambda item: item.update(objects=[]),
    lambda item: item["objects"].pop(),
    lambda item: item["objects"][0].update(sha256="0" * 64),
    lambda item: item["objects"][0].update(generation=""),
    lambda item: item["objects"][0].pop("generation"),
    lambda item: item.update(manifest_sha256="0" * 64),
])
def test_model_cache_evidence_rejects_any_change(change) -> None:
    module = _load("capture_edai2_evidence", "scripts/qa/capture_edai2_evidence.py")
    payload = _cache_evidence()
    change(payload)
    with pytest.raises(ValueError):
        module.verify_model_cache(payload)
