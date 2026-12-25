"""Offline tests for scripts.llm.build_index using local fakes."""

from __future__ import annotations

import asyncio
import json
import sys
import time
import urllib.request
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from e29_fakes import import_real


COMMIT = "0123456789abcdef0123456789abcdef01234567"
CANONICAL = "canonical-evidence-" + COMMIT


@pytest.fixture
def build_index():
    return import_real("scripts.llm.build_index")


def _assert_parse_error(build_index, argv, monkeypatch, capsys, message: str) -> None:
    monkeypatch.setattr(sys, "argv", ["build_index"])
    with pytest.raises(SystemExit) as caught:
        build_index.parse_args(argv)
    assert caught.value.code == 2
    err = capsys.readouterr().err
    lines = err.splitlines()
    assert lines[0].startswith("usage: build_index")
    assert lines[-1] == f"build_index: error: {message}"


def _populated_argv(skip: tuple[str, ...] = ()) -> list[str]:
    options: list[tuple[str, str | None]] = [
        ("--mode", "candidate"),
        ("--index-version", CANONICAL),
        ("--readback", None),
        ("--section03-manifest", "manifest.json"),
        ("--effective-at", "2026-05-06T07:08:09Z"),
        ("--index-purpose", "canonical-evidence"),
        ("--trigger-airflow", None),
        ("--dag-id", "rag_index_pipeline"),
        ("--reject-index-purpose", "local-bootstrap-sentinel"),
        ("--reject-index-version-prefix", "old-prefix-"),
        ("--reject-index-version", "old-version"),
        ("--reject-bootstrap-artifact-reuse", None),
        ("--bootstrap-evidence", "bootstrap.json"),
        ("--wait", None),
        ("--promote-if-gates", None),
        ("--verify-datahub", None),
        ("--commit-sha", COMMIT),
        ("--airflow-url", "https://airflow.example.com"),
        ("--airflow-auth-env", "E29_AIRFLOW_AUTH"),
        ("--datahub-url", "https://datahub.example.com"),
        ("--dag-result", "dag_result.json"),
        ("--source-root", "source-root"),
        ("--dry-run", None),
        ("--serve", None),
        ("--kubeconfig", "kubeconfig"),
        ("--context", "edai2-gke"),
        ("--inject-validation-failure", None),
        ("--verify-active-unchanged", None),
        ("--rollback-to-previous", None),
        ("--previous-good", "previous-good-v1"),
        ("--restore-current", None),
        ("--output", "output.json"),
        ("--chat-base-url", "https://chat.example.com"),
        ("--postgres-dsn", "postgresql://example/db"),
    ]
    argv: list[str] = []
    for flag, value in options:
        if flag in skip:
            continue
        argv.append(flag)
        if value is not None:
            argv.append(value)
    return argv


def _expected_populated() -> dict[str, Any]:
    return {
        "mode": "candidate",
        "index_version": CANONICAL,
        "readback": True,
        "section03_manifest": Path("manifest.json"),
        "effective_at": "2026-05-06T07:08:09Z",
        "index_purpose": "canonical-evidence",
        "trigger_airflow": True,
        "dag_id": "rag_index_pipeline",
        "reject_index_purpose": "local-bootstrap-sentinel",
        "reject_index_version_prefix": "old-prefix-",
        "reject_index_version": "old-version",
        "reject_bootstrap_artifact_reuse": True,
        "bootstrap_evidence": Path("bootstrap.json"),
        "wait": True,
        "promote_if_gates": True,
        "verify_datahub": True,
        "commit_sha": COMMIT,
        "airflow_url": "https://airflow.example.com",
        "airflow_auth_env": "E29_AIRFLOW_AUTH",
        "datahub_url": "https://datahub.example.com",
        "dag_result": Path("dag_result.json"),
        "source_root": Path("source-root"),
        "dry_run": True,
        "serve": True,
        "kubeconfig": Path("kubeconfig"),
        "context": "edai2-gke",
        "inject_validation_failure": True,
        "verify_active_unchanged": True,
        "rollback_to_previous": True,
        "previous_good": "previous-good-v1",
        "restore_current": True,
        "output": Path("output.json"),
        "chat_base_url": "https://chat.example.com",
        "postgres_dsn": "postgresql://example/db",
    }


def _trigger_argv(**overrides: str | None) -> list[str]:
    options: dict[str, str | None] = {
        "--dag-id": "rag_index_pipeline",
        "--source-root": "source-root",
        "--index-version": CANONICAL,
        "--index-purpose": "canonical-evidence",
        "--commit-sha": COMMIT,
        "--airflow-url": "https://airflow.example.com",
        "--airflow-auth-env": "E29_AIRFLOW_AUTH",
        "--dag-result": "dag_result.json",
        "--bootstrap-evidence": "bootstrap.json",
        "--output": "run.json",
    }
    options.update(overrides)
    argv = ["--trigger-airflow"]
    for flag, value in options.items():
        if value is None:
            continue
        argv.extend([flag, value])
    return argv


def _expected_trigger_kwargs(datahub: dict[str, Any]) -> dict[str, Any]:
    return {
        "dag_result": {"marker": "dag-result", "note": "café"},
        "bootstrap_evidence": {"marker": "bootstrap", "note": "naïve"},
        "datahub": datahub,
        "index_version": CANONICAL,
        "expected_commit": COMMIT,
    }


def _write_trigger_evidence(tmp_path: Path) -> None:
    (tmp_path / "dag_result.json").write_text(
        '{"marker": "dag-result", "note": "café"}', encoding="utf-8"
    )
    (tmp_path / "bootstrap.json").write_text(
        '{"marker": "bootstrap", "note": "naïve"}', encoding="utf-8"
    )


class _Response:
    def __init__(self, payload: Any) -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class _StopServe(Exception):
    pass


class _Tag:
    def __str__(self) -> str:
        return "tag-value"


def _install_module(monkeypatch, name: str, **attrs: Any) -> None:
    fake = ModuleType(name)
    for key, value in attrs.items():
        setattr(fake, key, value)
    monkeypatch.setitem(sys.modules, name, fake)


def _snapshot_files(root: Path) -> None:
    (root / "nested").mkdir(parents=True)
    (root / "a.txt").write_bytes(b"alpha")
    (root / "b.txt").write_bytes(b"beta")
    (root / "nested" / "c.bin").write_bytes(b"gamma")


def _write_operations_sources(root: Path) -> Path:
    root.mkdir(parents=True)
    records = {
        "customer-order-frequency.md": (
            "metric_definition",
            "customer-order-frequency",
            "Order frequency body\n",
        ),
        "customer-order-frequency-contract.md": (
            "data_contract",
            "customer-order-frequency-contract",
            "Contract body\n",
        ),
        "customer-order-frequency-runbook.md": (
            "runbook",
            "customer-order-frequency-runbook",
            "Runbook body\n",
        ),
    }
    for name, (category, document_id, body) in records.items():
        path = root / name
        path.write_bytes(
            (
                "---\n"
                f"document_id: {document_id}\n"
                f"category: {category}\n"
                "version: 1.0.0\n"
                "effective_from: 2025-01-01T00:00:00Z\n"
                "effective_to: null\n"
                "---\n"
                f"{body}"
            ).encode("utf-8")
        )
    return root


def _write_expected_sources(root: Path) -> Path:
    root.mkdir(parents=True)
    specs = {
        "returns.md": ("returns-policy", "returns"),
        "shipping.md": ("shipping-policy", "shipping"),
        "cancellation.md": ("cancellation-policy", "cancellation"),
        "payments.md": ("payments-policy", "payments"),
        "promotions.md": ("promotions-policy", "promotions"),
        "warranties.md": ("warranties-policy", "warranties"),
        "privacy.md": ("privacy-policy", "privacy"),
        "marketplace_support.md": ("marketplace-support-policy", "marketplace_support"),
    }
    for filename, (document_id, category) in specs.items():
        if filename == "returns.md":
            historical = (
                "---\n"
                f"document_id: {document_id}\n"
                f"category: {category}\n"
                "version: 1.0.0\n"
                "effective_from: 2025-01-01T00:00:00Z\n"
                "effective_to: 2026-01-01T00:00:00Z\n"
                "---\n"
                "# Policy\n\n"
                + " ".join(["policy"] * 160)
                + "\n"
            )
            current = (
                "---\n"
                f"document_id: {document_id}\n"
                f"category: {category}\n"
                "version: 1.1.0\n"
                "effective_from: 2026-01-01T00:00:00Z\n"
                "effective_to: null\n"
                "---\n"
                "# Policy\n\n"
                + " ".join(["policy"] * 160)
                + "\n"
            )
            raw = (historical + "<!-- version-separator -->\n" + current).encode("utf-8")
        else:
            raw = (
                "---\n"
                f"document_id: {document_id}\n"
                f"category: {category}\n"
                "version: 1.0.0\n"
                "effective_from: 2025-01-01T00:00:00Z\n"
                "effective_to: null\n"
                "---\n"
                "# Policy\n\n"
                + " ".join(["policy"] * 300)
                + "\n"
            ).encode("utf-8")
        (root / filename).write_bytes(raw)
    return root


class _FakeTokenizer:
    def __call__(self, text: str, *, add_special_tokens: bool, return_offsets_mapping: bool):
        assert add_special_tokens is False
        assert return_offsets_mapping is True
        return {"input_ids": [1], "offset_mapping": [(0, len(text))]}

    def encode(self, text: str, *, add_special_tokens: bool) -> list[int]:
        assert add_special_tokens is False
        return [7]

    def decode(
        self,
        token_ids: list[int],
        *,
        skip_special_tokens: bool,
        clean_up_tokenization_spaces: bool,
    ) -> str:
        assert skip_special_tokens is False
        assert clean_up_tokenization_spaces is False
        return "decoded window"


class _FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [[1.0] + [0.0] * 383 for _ in texts]


def _install_pipeline_fakes(monkeypatch, snapshot_root: Path) -> dict[str, list[Any]]:
    calls: dict[str, list[Any]] = {"snapshot": [], "embedders": []}

    def snapshot_download(*, repo_id: str, revision: str, local_files_only: bool) -> str:
        calls["snapshot"].append(
            {"repo_id": repo_id, "revision": revision, "local_files_only": local_files_only}
        )
        return str(snapshot_root)

    def make_embedder() -> _FakeEmbedder:
        embedder = _FakeEmbedder()
        calls["embedders"].append(embedder)
        return embedder

    monkeypatch.setattr("scripts.llm.build_index.snapshot_download", snapshot_download)
    monkeypatch.setattr("vina_bim_shop.llm.indexing._load_tokenizer", lambda: _FakeTokenizer())
    monkeypatch.setattr("vina_bim_shop.llm.indexing.PinnedBgeEmbedder", make_embedder)
    return calls


def test_parse_args_full_readback_command(build_index) -> None:
    assert vars(build_index.parse_args(_populated_argv())) == _expected_populated()


def test_parse_args_full_serve_command(build_index) -> None:
    expected = _expected_populated()
    expected.update({"readback": False})
    assert vars(build_index.parse_args(_populated_argv(("--readback",)))) == expected


def test_parse_args_full_trigger_command(build_index) -> None:
    expected = _expected_populated()
    expected.update({"readback": False, "serve": False})
    assert (
        vars(build_index.parse_args(_populated_argv(("--readback", "--serve")))) == expected
    )


def test_parse_args_full_rollback_command(build_index) -> None:
    expected = _expected_populated()
    expected.update({"readback": False, "serve": False, "trigger_airflow": False})
    assert (
        vars(
            build_index.parse_args(
                _populated_argv(("--readback", "--serve", "--trigger-airflow"))
            )
        )
        == expected
    )


def test_parse_args_full_dry_run_command(build_index) -> None:
    expected = _expected_populated()
    expected.update(
        {
            "readback": False,
            "serve": False,
            "trigger_airflow": False,
            "inject_validation_failure": False,
            "verify_active_unchanged": False,
            "rollback_to_previous": False,
            "restore_current": False,
            "operations": False,
        }
    )
    argv = _populated_argv(
        (
            "--readback",
            "--serve",
            "--trigger-airflow",
            "--inject-validation-failure",
            "--verify-active-unchanged",
            "--rollback-to-previous",
            "--restore-current",
        )
    )
    assert vars(build_index.parse_args(argv)) == expected


def test_parse_args_defaults_for_candidate_dry_run(build_index, tmp_path: Path) -> None:
    (tmp_path / "customer-order-frequency.md").write_text("present", encoding="utf-8")
    expected = {
        "mode": "candidate",
        "index_version": None,
        "readback": False,
        "section03_manifest": None,
        "effective_at": None,
        "index_purpose": "local-bootstrap-sentinel",
        "trigger_airflow": False,
        "dag_id": None,
        "reject_index_purpose": None,
        "reject_index_version_prefix": None,
        "reject_index_version": None,
        "reject_bootstrap_artifact_reuse": False,
        "bootstrap_evidence": None,
        "wait": False,
        "promote_if_gates": False,
        "verify_datahub": False,
        "commit_sha": None,
        "airflow_url": None,
        "airflow_auth_env": None,
        "datahub_url": None,
        "dag_result": None,
        "source_root": tmp_path,
        "dry_run": True,
        "serve": False,
        "kubeconfig": None,
        "context": None,
        "inject_validation_failure": False,
        "verify_active_unchanged": False,
        "rollback_to_previous": False,
        "previous_good": None,
        "restore_current": False,
        "output": None,
        "chat_base_url": None,
        "postgres_dsn": None,
        "operations": True,
    }
    argv = ["--mode", "candidate", "--source-root", str(tmp_path), "--dry-run"]
    assert vars(build_index.parse_args(argv)) == expected


def test_parse_args_rejects_readback_without_required_options(
    build_index, monkeypatch, capsys
) -> None:
    cases = [
        ["--readback", "--section03-manifest", "manifest.json", "--output", "out.json"],
        ["--readback", "--index-version", "v1", "--output", "out.json"],
        ["--readback", "--index-version", "v1", "--section03-manifest", "manifest.json"],
        [
            "--readback",
            "--index-version",
            "",
            "--section03-manifest",
            "manifest.json",
            "--output",
            "out.json",
        ],
    ]
    for argv in cases:
        _assert_parse_error(
            build_index,
            argv,
            monkeypatch,
            capsys,
            "--readback requires --index-version, --section03-manifest, and --output",
        )


def test_parse_args_trigger_requires_each_required_option(
    build_index, monkeypatch, capsys
) -> None:
    required = [
        "--dag-id",
        "--source-root",
        "--index-version",
        "--commit-sha",
        "--airflow-url",
        "--airflow-auth-env",
        "--dag-result",
        "--bootstrap-evidence",
        "--output",
    ]
    for missing in required:
        _assert_parse_error(
            build_index,
            _trigger_argv(**{missing: None}),
            monkeypatch,
            capsys,
            f"--trigger-airflow requires --{missing[2:]}",
        )


def test_parse_args_trigger_rejection_rules(build_index, monkeypatch, capsys) -> None:
    https_message = (
        "--trigger-airflow requires an explicit https:// --airflow-url "
        "(http/localhost guesses forbidden)"
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--airflow-url": "http://localhost:8080"}),
        monkeypatch,
        capsys,
        https_message,
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--airflow-url": "HTTPS://airflow.example.com"}),
        monkeypatch,
        capsys,
        https_message,
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--index-purpose": "local-bootstrap-sentinel"}),
        monkeypatch,
        capsys,
        "--trigger-airflow requires --index-purpose canonical-evidence",
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--reject-index-purpose": "canonical-evidence"}),
        monkeypatch,
        capsys,
        "index purpose is rejected",
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--reject-index-version-prefix": "canonical-evidence-"}),
        monkeypatch,
        capsys,
        "index version prefix is rejected",
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--reject-index-version": CANONICAL}),
        monkeypatch,
        capsys,
        "index version is rejected",
    )
    _assert_parse_error(
        build_index,
        _trigger_argv(**{"--dag-id": "other_pipeline"}),
        monkeypatch,
        capsys,
        "only the rag_index_pipeline DAG is authorized",
    )
    empty_version = build_index.parse_args(
        _trigger_argv(**{"--index-version": "", "--reject-index-version-prefix": "X"})
    )
    assert empty_version.index_version == ""
    assert empty_version.reject_index_version_prefix == "X"


def test_parse_args_trigger_rejections_allow_nonmatching_filters(build_index) -> None:
    args = build_index.parse_args(
        _trigger_argv(
            **{
                "--reject-index-purpose": "some-other-purpose",
                "--reject-index-version-prefix": "zzz-",
                "--reject-index-version": "other-version",
            }
        )
    )
    assert args.reject_index_purpose == "some-other-purpose"
    assert args.reject_index_version_prefix == "zzz-"
    assert args.reject_index_version == "other-version"


def test_parse_args_live_requires_each_option(build_index, monkeypatch, capsys) -> None:
    for flag in (
        "--inject-validation-failure",
        "--verify-active-unchanged",
        "--rollback-to-previous",
        "--restore-current",
    ):
        _assert_parse_error(
            build_index,
            [flag],
            monkeypatch,
            capsys,
            "live index rollback requires --index-version",
        )
    base = [
        "--verify-active-unchanged",
        "--index-version",
        "v4-bad",
        "--output",
        "out.json",
        "--previous-good",
        "v2",
        "--chat-base-url",
        "https://chat.example.com",
    ]
    requirements = [
        ("--index-version", "--index-version"),
        ("--output", "--output"),
        ("--previous-good", "--previous-good"),
        ("--chat-base-url", "--chat-base-url"),
    ]
    for option, message_suffix in requirements:
        argv: list[str] = []
        skip_next = False
        for item in base:
            if skip_next:
                skip_next = False
                continue
            if item == option:
                skip_next = True
                continue
            argv.append(item)
        _assert_parse_error(
            build_index,
            argv,
            monkeypatch,
            capsys,
            f"live index rollback requires {message_suffix}",
        )


def test_parse_args_live_kubeconfig_and_context_pair(
    build_index, monkeypatch, capsys
) -> None:
    base = [
        "--verify-active-unchanged",
        "--index-version",
        "v4-bad",
        "--output",
        "out.json",
        "--previous-good",
        "v2",
        "--chat-base-url",
        "https://chat.example.com",
    ]
    _assert_parse_error(
        build_index,
        base + ["--kubeconfig", "kubeconfig"],
        monkeypatch,
        capsys,
        "--kubeconfig and --context are required together",
    )
    _assert_parse_error(
        build_index,
        base + ["--context", "edai2-gke"],
        monkeypatch,
        capsys,
        "--kubeconfig and --context are required together",
    )
    neither = build_index.parse_args(base)
    assert neither.kubeconfig is None
    assert neither.context is None
    both = build_index.parse_args(
        base + ["--kubeconfig", "kubeconfig", "--context", "edai2-gke"]
    )
    assert both.kubeconfig == Path("kubeconfig")
    assert both.context == "edai2-gke"


def test_parse_args_candidate_validation_errors(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    _assert_parse_error(
        build_index,
        ["--mode", "candidate", "--source-root", str(tmp_path), "--dry-run"],
        monkeypatch,
        capsys,
        "historical candidate dry run requires --index-version",
    )
    _assert_parse_error(
        build_index,
        ["--source-root", str(tmp_path)],
        monkeypatch,
        capsys,
        "candidate dry run requires --mode and --source-root",
    )
    _assert_parse_error(
        build_index,
        ["--mode", "candidate", "--dry-run"],
        monkeypatch,
        capsys,
        "candidate dry run requires --mode and --source-root",
    )
    _assert_parse_error(
        build_index,
        ["--mode", "candidate", "--source-root", str(tmp_path), "--index-version", "v1"],
        monkeypatch,
        capsys,
        "--dry-run is required; candidate storage is not available",
    )
    for option, argv in (
        ("--mode", ["--mode", "bad-mode", "--source-root", str(tmp_path), "--dry-run"]),
        ("--index-purpose", _trigger_argv(**{"--index-purpose": "bad-purpose"})),
    ):
        with pytest.raises(SystemExit) as caught:
            build_index.parse_args(argv)
        assert caught.value.code == 2
        assert f"argument {option}: invalid choice" in capsys.readouterr().err
    _assert_parse_error(
        build_index,
        ["--trigger-airflow"],
        monkeypatch,
        capsys,
        "--trigger-airflow requires --dag-id",
    )


def test_parse_args_candidate_operations_flag_true_and_false(
    build_index, tmp_path: Path
) -> None:
    operations_root = _write_operations_sources(tmp_path / "ops")
    operations = build_index.parse_args(
        ["--mode", "candidate", "--source-root", str(operations_root), "--dry-run"]
    )
    assert operations.operations is True
    historical_root = tmp_path / "historical"
    historical_root.mkdir()
    historical = build_index.parse_args(
        [
            "--mode",
            "candidate",
            "--source-root",
            str(historical_root),
            "--index-version",
            "v1",
            "--dry-run",
        ]
    )
    assert historical.operations is False


def test_build_report_operations_branch(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    source_root = _write_operations_sources(tmp_path / "ops")
    snapshot_root = tmp_path / "snapshot"
    _snapshot_files(snapshot_root)
    calls = _install_pipeline_fakes(monkeypatch, snapshot_root)
    args = build_index.parse_args(
        [
            "--mode",
            "candidate",
            "--source-root",
            str(source_root),
            "--index-purpose",
            "canonical-evidence",
            "--dry-run",
        ]
    )
    expected = {
        "index_version": "rag-1f124204e948dc9848ba9a74575cdd909c5341f576eac79e4e643183dffdfd0e",
        "candidate_label": "operations",
        "document_count": 3,
        "document_version_count": 3,
        "chunk_count": 3,
        "embedding_dimension": 384,
        "source_sha256": {
            "customer-order-frequency-contract.md": "ef9bacb4154798e5eba38fddc38367786788b56025113a701ee150f327fdc933",
            "customer-order-frequency-runbook.md": "22862b2087ede77c969d1ff20f608c0479c585e1c3f94e0e0b39247bdd3cb139",
            "customer-order-frequency.md": "d69c964b2493ff23eb1960f637be1dd4c574160aaa3fdf03d6d5cedde487aa03",
        },
        "version_content_sha256": {
            "customer-order-frequency-contract@1.0.0": "d8ca504119650a65b1da6855edebaff522661da993df59a2aba7bf85dad9877d",
            "customer-order-frequency-runbook@1.0.0": "536113498431e72b4f74eadde58eda5d83951885961e5395338b993fb75cdfda",
            "customer-order-frequency@1.0.0": "05da569d9d8695e48294eb06d362a5087e1e472c641806638eb711af44769a3b",
        },
        "chunk_content_sha256": {
            "85e0e8d71978e58b0bf37f4df9d7924bf46face226a9126dc2285f06a2e8f01f": "d8ca504119650a65b1da6855edebaff522661da993df59a2aba7bf85dad9877d",
            "e37bf777a507a08d7216487aa1bf432c60bafc95e1b81ebe57b5de193575adab": "536113498431e72b4f74eadde58eda5d83951885961e5395338b993fb75cdfda",
            "8661e178529ff94e10e8ec494ba4efcda74f564dbd7f6772b8d7765551b8feae": "05da569d9d8695e48294eb06d362a5087e1e472c641806638eb711af44769a3b",
        },
        "embedding_sha256": {
            "85e0e8d71978e58b0bf37f4df9d7924bf46face226a9126dc2285f06a2e8f01f": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "e37bf777a507a08d7216487aa1bf432c60bafc95e1b81ebe57b5de193575adab": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "8661e178529ff94e10e8ec494ba4efcda74f564dbd7f6772b8d7765551b8feae": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
        },
        "embedding_model": "BAAI/bge-small-en-v1.5",
        "embedding_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "tokenizer_model": "BAAI/bge-small-en-v1.5",
        "tokenizer_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "dry_run": True,
        "evidence_label": "canonical-evidence",
        "model_file_sha256": {
            "a.txt": "8ed3f6ad685b959ead7022518e1af76cd816f8e8ec7ccdda1ed4018e8f2223f8",
            "b.txt": "f44e64e75f3948e9f73f8dfa94721c4ce8cbb4f265c4790c702b2d41cfbf2753",
            "nested/c.bin": "be9d587defa1f0c09ef49eb17e206983a5f8f8289e4281860bd0ee5a19592c67",
        },
        "promotion": False,
        "storage_written": False,
        "report_sha256": "efff475e5743013f5d6ae9e4c7978193da7020c4553c9b07ed169d6bbcdb453b",
    }
    expected_snapshot_call = {
        "repo_id": "BAAI/bge-small-en-v1.5",
        "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "local_files_only": True,
    }

    payload = asyncio.run(build_index.build_report(args))
    assert payload == expected
    assert calls["snapshot"] == [expected_snapshot_call]
    assert len(calls["embedders"]) == 1
    assert calls["embedders"][0].calls == [
        ["Contract body\n", "Runbook body\n", "Order frequency body\n"]
    ]

    args.index_version = expected["index_version"]
    assert asyncio.run(build_index.build_report(args)) == expected
    assert calls["snapshot"] == [expected_snapshot_call, expected_snapshot_call]


def test_build_report_operations_version_mismatch(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    source_root = _write_operations_sources(tmp_path / "ops")
    snapshot_root = tmp_path / "snapshot"
    _snapshot_files(snapshot_root)
    _install_pipeline_fakes(monkeypatch, snapshot_root)
    args = build_index.parse_args(
        ["--mode", "candidate", "--source-root", str(source_root), "--dry-run"]
    )
    args.index_version = "requested-version"
    with pytest.raises(ValueError) as caught:
        asyncio.run(build_index.build_report(args))
    assert (
        str(caught.value)
        == "Requested index version differs from the operations input identity"
    )


def test_build_report_historical_branch(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    source_root = _write_expected_sources(tmp_path / "knowledge")
    snapshot_root = tmp_path / "snapshot"
    _snapshot_files(snapshot_root)
    calls = _install_pipeline_fakes(monkeypatch, snapshot_root)
    args = build_index.parse_args(
        [
            "--mode",
            "candidate",
            "--source-root",
            str(source_root),
            "--index-version",
            "historical-v1",
            "--index-purpose",
            "local-bootstrap-sentinel",
            "--dry-run",
        ]
    )
    expected = {
        "index_version": "historical-v1",
        "candidate_label": "ci-bootstrap",
        "document_count": 8,
        "document_version_count": 9,
        "chunk_count": 9,
        "embedding_dimension": 384,
        "source_sha256": {
            "returns.md": "4ec1dfdc9b441a1127441fe7e0d61c64157431041f039a8327ffb6e2f6d98231",
            "shipping.md": "3a181f07f086d9f7929b153fd8ee1b3493e8dc48f0bfd12a3cd182eb3a8db8e4",
            "cancellation.md": "c7806b03e8ec8642fdf5634640624a42620f705cef274172dc0775117e7ab5df",
            "payments.md": "709830db7f9078c13788f8118c3085a7f258ff2ea409a776ecb3fbb1806588ef",
            "promotions.md": "083682ebfc77df352442448577783c287914b9b6dced2ad4cfce25e22034aa0a",
            "warranties.md": "8ef078ce3e3bffd36004927be0009142aa9693417332cc26a99d653717005dbc",
            "privacy.md": "6670d282c928790dce8d6eb50750ca46ae9149df4b70e0a704d8d8f88ad7fb01",
            "marketplace_support.md": "659a87a325ac67b0b95b2cf5251ecef95b32580e7153926268945e61de3c1448",
        },
        "version_content_sha256": {
            "returns-policy@1.0.0": "6865b719531a6872917d6c707f59873bbe18c73552de4dc57b5c200db8172796",
            "returns-policy@1.1.0": "6865b719531a6872917d6c707f59873bbe18c73552de4dc57b5c200db8172796",
            "shipping-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
            "cancellation-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
            "payments-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
            "promotions-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
            "warranties-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
            "privacy-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
            "marketplace-support-policy@1.0.0": "cdd912c9fa1853d101e86410ace02d3b0797a066dd048e1baa65f4643a5d84da",
        },
        "chunk_content_sha256": {
            "3e530613efbd146e5a643650ec603077f2231254d9662b1ec2e7d3d1bffddfee": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "3e7ef3dc78522fe9442962d788c6ce7f2c28fc77e451cc654a2966fa3e203913": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "1f7697e33f5e66b08f477377997e39ca237ec70be9e258318f23274456763985": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "9d2004be6679b19517192f2fcb29cb982cffed9d0a19c822afb6cba39db6b33a": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "3fce2641af106d8ecf3bbcbd791f1c3053aa4979fc484f4d97c42c0310f79882": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "62ce944f87f99203ca89345dfbcf6e5297e01b3e03eb2e0212d8d190e7cb5aa5": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "fc3072524d6ff66697e08df13879f8a05141ff1dd726d035ecc0cb5670dec11b": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "7a38a6949d6ebe961d3f19cba18a128a7f681a93ec5a023568b1e5598b9ba7d7": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
            "5160cf24fa5c01169cd6448dd949ad31b754418dfa5a6065315187faec99c92b": "2273d0bb0e9640eeab90211cf6c223921a9a320dc17725f52927f0744a1a328c",
        },
        "embedding_sha256": {
            "3e530613efbd146e5a643650ec603077f2231254d9662b1ec2e7d3d1bffddfee": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "3e7ef3dc78522fe9442962d788c6ce7f2c28fc77e451cc654a2966fa3e203913": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "1f7697e33f5e66b08f477377997e39ca237ec70be9e258318f23274456763985": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "9d2004be6679b19517192f2fcb29cb982cffed9d0a19c822afb6cba39db6b33a": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "3fce2641af106d8ecf3bbcbd791f1c3053aa4979fc484f4d97c42c0310f79882": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "62ce944f87f99203ca89345dfbcf6e5297e01b3e03eb2e0212d8d190e7cb5aa5": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "fc3072524d6ff66697e08df13879f8a05141ff1dd726d035ecc0cb5670dec11b": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "7a38a6949d6ebe961d3f19cba18a128a7f681a93ec5a023568b1e5598b9ba7d7": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
            "5160cf24fa5c01169cd6448dd949ad31b754418dfa5a6065315187faec99c92b": "373421642a44f7412f4316b06f4e62f24ef7b30c879338577170cfadcf591baa",
        },
        "embedding_model": "BAAI/bge-small-en-v1.5",
        "embedding_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "tokenizer_model": "BAAI/bge-small-en-v1.5",
        "tokenizer_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "dry_run": True,
        "evidence_label": "local-bootstrap-sentinel",
        "model_file_sha256": {
            "a.txt": "8ed3f6ad685b959ead7022518e1af76cd816f8e8ec7ccdda1ed4018e8f2223f8",
            "b.txt": "f44e64e75f3948e9f73f8dfa94721c4ce8cbb4f265c4790c702b2d41cfbf2753",
            "nested/c.bin": "be9d587defa1f0c09ef49eb17e206983a5f8f8289e4281860bd0ee5a19592c67",
        },
        "promotion": False,
        "storage_written": False,
        "report_sha256": "7866a597a1c76aa38b7ae10daf07c593777548ee15895069ea835905ed636e58",
    }
    expected_snapshot_call = {
        "repo_id": "BAAI/bge-small-en-v1.5",
        "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "local_files_only": True,
    }

    payload = asyncio.run(build_index.build_report(args))
    assert payload == expected
    assert calls["snapshot"] == [expected_snapshot_call]
    assert len(calls["embedders"]) == 1
    assert calls["embedders"][0].calls == [["decoded window"] * 9]

    del args.operations
    assert asyncio.run(build_index.build_report(args)) == expected


def test_main_readback(build_index, monkeypatch, capsys, tmp_path: Path) -> None:
    readback_calls = []

    async def fake_readback(index, manifest, effective_at, output):
        readback_calls.append((index, manifest, effective_at, output))
        return {"text": "café", "tag": _Tag()}

    _install_module(
        monkeypatch,
        "vina_bim_shop.orchestration.operations_rag_runtime",
        readback=fake_readback,
    )
    monkeypatch.chdir(tmp_path)
    assert (
        build_index.main(
            [
                "--readback",
                "--index-version",
                "test_idx_001",
                "--section03-manifest",
                "manifest.json",
                "--effective-at",
                "2026-05-06T07:08:09Z",
                "--output",
                "readback.json",
            ]
        )
        == 0
    )
    assert readback_calls == [
        (
            "test_idx_001",
            Path("manifest.json"),
            "2026-05-06T07:08:09Z",
            Path("readback.json"),
        )
    ]
    assert capsys.readouterr().out == (
        "{\n"
        '  "text": "caf\\u00e9",\n'
        '  "tag": "tag-value"\n'
        "}\n"
    )


def test_main_serve_prints_once_and_sleeps(build_index, monkeypatch, capsys) -> None:
    sleep_calls = []
    def fake_sleep(seconds):
        sleep_calls.append(seconds)
        raise _StopServe()

    monkeypatch.setattr(time, "sleep", fake_sleep)
    with pytest.raises(_StopServe):
        build_index.main(["--serve", "--index-purpose", "canonical-evidence"])
    assert sleep_calls == [60]
    expected_line = (
        '{"canonical_owner": "airflow-rag-pipeline", '
        '"index_purpose": "canonical-evidence", "mode": "serve"}'
    )
    assert capsys.readouterr().out == expected_line + "\n"


def _install_trigger_harness(
    build_index,
    monkeypatch,
    capsys,
    responses: list[Any],
    evidence_result: dict[str, Any],
    *,
    verify_error: Exception | None = None,
):
    requests = []
    verify_calls = []
    evidence_calls = []
    sleeps = []

    def fake_urlopen(request, *, timeout):
        requests.append(
            {
                "url": request.full_url,
                "method": request.get_method(),
                "data": request.data,
                "headers": dict(request.header_items()),
                "timeout": timeout,
            }
        )
        if not responses:
            raise AssertionError("unexpected HTTP request")
        return _Response(responses.pop(0))

    def fake_verify_canonical(index_version, commit_sha):
        verify_calls.append((index_version, commit_sha))
        if verify_error is not None:
            raise verify_error
        return index_version

    def fake_verify_airflow(
        *,
        dag_result,
        bootstrap_evidence,
        datahub,
        index_version,
        expected_commit,
    ):
        evidence_calls.append(
            {
                "dag_result": dag_result,
                "bootstrap_evidence": bootstrap_evidence,
                "datahub": datahub,
                "index_version": index_version,
                "expected_commit": expected_commit,
            }
        )
        return dict(evidence_result)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(build_index, "verify_canonical_identity", fake_verify_canonical)
    monkeypatch.setattr(build_index, "verify_airflow_evidence", fake_verify_airflow)
    monkeypatch.setattr(time, "sleep", lambda seconds: sleeps.append(seconds))
    return {
        "requests": requests,
        "responses": responses,
        "verify_calls": verify_calls,
        "evidence_calls": evidence_calls,
        "sleeps": sleeps,
    }


def test_main_trigger_initial_success_path(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    result = {"promoted": False, "datahub_read_back": False, "detail": "café"}
    harness = _install_trigger_harness(
        build_index, monkeypatch, capsys, [{"dag_run_id": "run-42"}], result
    )
    expected_output = (
        '{"dag_run_id": "run-42", "datahub_read_back": false, '
        '"detail": "caf\\u00e9", "promoted": false}\n'
    )

    assert build_index.main(_trigger_argv()) == 0
    assert harness["verify_calls"] == [(CANONICAL, COMMIT)]
    assert harness["evidence_calls"] == [
        _expected_trigger_kwargs(
            {"dataset_urns": [], "active_version": None, "response_hashes": []}
        )
    ]
    assert harness["requests"] == [
        {
            "url": "https://airflow.example.com/api/v1/dags/rag_index_pipeline/dagRuns",
            "method": "POST",
            "data": (
                '{"conf": {"index_version": "'
                + CANONICAL
                + '", "index_purpose": "canonical-evidence"}}'
            ).encode("utf-8"),
            "headers": {
                "Authorization": "Basic dXNlcjpwYXNz",
                "Content-type": "application/json",
            },
            "timeout": 60,
        }
    ]
    assert harness["sleeps"] == []
    assert Path("run.json").read_text(encoding="utf-8") == expected_output
    assert capsys.readouterr().out == (
        '{"index_run": "run.json", "live_execution": true}\n'
    )


def test_main_trigger_wait_datahub_and_promotion_gate(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    datahub = {
        "dataset_urns": ["urn:li:dataset:one"],
        "active_version": CANONICAL,
        "response_hashes": ["a" * 64],
    }
    result = {"promoted": True, "datahub_read_back": True}
    harness = _install_trigger_harness(
        build_index,
        monkeypatch,
        capsys,
        [
            {"dag_run_id": "run-42"},
            {"state": "running"},
            {"state": "success"},
            datahub,
        ],
        result,
    )

    assert (
        build_index.main(
            _trigger_argv()
            + ["--wait", "--verify-datahub", "--promote-if-gates"]
        )
        == 0
    )
    assert harness["sleeps"] == [60]
    assert harness["verify_calls"] == [(CANONICAL, COMMIT)]
    assert harness["evidence_calls"] == [_expected_trigger_kwargs(datahub)]
    status_url = (
        "https://airflow.example.com/api/v1/dags/rag_index_pipeline/dagRuns/run-42"
    )
    datahub_url = (
        "https://airflow.example.com/api/v1/dags/rag_index_pipeline/dagRuns/run-42/"
        "taskInstances/emit_active_lineage_and_read_back/xcomEntries/return_value"
    )
    headers = {
        "Authorization": "Basic dXNlcjpwYXNz",
        "Content-type": "application/json",
    }
    assert harness["requests"][1:] == [
        {
            "url": status_url,
            "method": "GET",
            "data": None,
            "headers": headers,
            "timeout": 60,
        },
        {
            "url": status_url,
            "method": "GET",
            "data": None,
            "headers": headers,
            "timeout": 60,
        },
        {
            "url": datahub_url,
            "method": "GET",
            "data": None,
            "headers": headers,
            "timeout": 60,
        },
    ]
    assert Path("run.json").read_text(encoding="utf-8") == (
        '{"dag_run_id": "run-42", "datahub_read_back": true, "promoted": true}\n'
    )


def test_main_trigger_auth_variable_must_hold_user_password(
    build_index, monkeypatch
) -> None:
    monkeypatch.delenv("E29_AIRFLOW_AUTH", raising=False)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)

    def forbidden_urlopen(request, *, timeout):
        raise AssertionError("HTTP must not start without user:password credentials")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden_urlopen)
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv())
    assert caught.value.code == "--airflow-auth-env must name a user:password variable"
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "missing-colon")
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv())
    assert caught.value.code == "--airflow-auth-env must name a user:password variable"


def test_main_trigger_missing_run_id_is_wrapped(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    result: dict[str, Any] = {}
    harness = _install_trigger_harness(
        build_index, monkeypatch, None, [{"dag_run_id": ""}], result
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv())
    assert (
        str(caught.value)
        == "canonical evidence run failed: Airflow DAG trigger returned no run id"
    )
    assert len(harness["requests"]) == 1
    assert harness["evidence_calls"] == []


def test_main_trigger_identity_error_is_wrapped(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    result: dict[str, Any] = {}
    harness = _install_trigger_harness(
        build_index,
        monkeypatch,
        None,
        [],
        result,
        verify_error=ValueError("commit SHA is invalid"),
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv())
    assert str(caught.value) == "canonical evidence run failed: commit SHA is invalid"
    assert harness["requests"] == []


def test_main_trigger_rejects_non_object_datahub_readback(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    result = {"promoted": True}
    harness = _install_trigger_harness(
        build_index,
        monkeypatch,
        None,
        [{"dag_run_id": "run-42"}, ["not", "an", "object"]],
        result,
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv() + ["--verify-datahub"])
    assert (
        str(caught.value)
        == "canonical evidence run failed: DataHub read-back is invalid"
    )
    assert len(harness["requests"]) == 2
    assert harness["evidence_calls"] == []


def test_main_trigger_promotion_gate_failure(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    result = {"promoted": False, "datahub_read_back": True}
    _install_trigger_harness(
        build_index,
        monkeypatch,
        None,
        [{"dag_run_id": "run-42"}],
        result,
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv() + ["--promote-if-gates"])
    assert str(caught.value) == "canonical evidence run failed: promotion gate did not pass"
    assert not Path("run.json").exists()


def test_main_trigger_failed_state_stops_polling(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    harness = _install_trigger_harness(
        build_index,
        monkeypatch,
        None,
        [{"dag_run_id": "run-42"}, {"state": "failed"}],
        {"promoted": True},
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv() + ["--wait"])
    assert (
        str(caught.value)
        == "canonical evidence run failed: Airflow DAG run did not succeed: failed"
    )
    assert len(harness["requests"]) == 2
    assert harness["sleeps"] == []


def test_main_trigger_polling_limit_and_missing_state_default(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    responses: list[Any] = [{"dag_run_id": "run-42"}] + [{} for _ in range(60)]
    harness = _install_trigger_harness(
        build_index, monkeypatch, None, responses, {"promoted": True}
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv() + ["--wait"])
    assert (
        str(caught.value)
        == "canonical evidence run failed: Airflow DAG run did not succeed: "
    )
    assert len(harness["requests"]) == 61
    assert harness["sleeps"] == [60] * 60
    assert harness["responses"] == []


def test_main_trigger_malformed_evidence_json_is_wrapped(
    build_index, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("dag_result.json").write_text("not json", encoding="utf-8")
    Path("bootstrap.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    _install_trigger_harness(
        build_index,
        monkeypatch,
        None,
        [{"dag_run_id": "run-42"}],
        {"promoted": True},
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(_trigger_argv())
    assert (
        str(caught.value)
        == "canonical evidence run failed: Expecting value: line 1 column 1 (char 0)"
    )


def test_main_trigger_creates_nested_output_parent(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_trigger_evidence(tmp_path)
    monkeypatch.setenv("E29_AIRFLOW_AUTH", "user:pass")
    _install_trigger_harness(
        build_index,
        monkeypatch,
        capsys,
        [{"dag_run_id": "run-42"}],
        {"promoted": True, "datahub_read_back": True},
    )
    output = tmp_path / "nested" / "deep" / "run.json"
    assert (
        build_index.main(
            [
                "--trigger-airflow",
                "--dag-id",
                "rag_index_pipeline",
                "--source-root",
                "source-root",
                "--index-version",
                CANONICAL,
                "--index-purpose",
                "canonical-evidence",
                "--commit-sha",
                COMMIT,
                "--airflow-url",
                "https://airflow.example.com",
                "--airflow-auth-env",
                "E29_AIRFLOW_AUTH",
                "--dag-result",
                "dag_result.json",
                "--bootstrap-evidence",
                "bootstrap.json",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    assert output.read_text(encoding="utf-8") == (
        '{"dag_run_id": "run-42", "datahub_read_back": true, "promoted": true}\n'
    )


def test_main_rollback_dispatch_and_output(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        build_index,
        "os",
        SimpleNamespace(environ={"EDAI2_POSTGRES_DSN": "postgresql://env/db"}),
    )
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    adapter_calls = []
    rollback_calls = []

    async def forbidden_build_report(args):
        raise AssertionError("default build_report branch is not expected")

    evidence = {
        "candidate_version": "v4-bad",
        "rollback_to": "v2",
        "promoted": False,
        "active_unchanged": True,
        "restored_current": True,
        "eval_pass": True,
        "detail": "café",
    }

    class FakeFeastPostgresAdapter:
        def __init__(self, *, dsn):
            adapter_calls.append(dsn)
            self.dsn = dsn

    def fake_run_index_rollback(
        *,
        adapter,
        candidate_version,
        previous_good,
        eval_fn,
        inject_validation_failure,
    ):
        rollback_calls.append(
            (adapter, candidate_version, previous_good, eval_fn, inject_validation_failure)
        )
        return dict(evidence)

    response_requests = []

    def fake_urlopen(request, *, timeout):
        response_requests.append((request.full_url, request.data, timeout))
        return _Response({"answer": "grounded answer"})

    _install_module(
        monkeypatch,
        "vina_bim_shop.llm.adapters.feast_postgres",
        FeastPostgresAdapter=FakeFeastPostgresAdapter,
    )
    monkeypatch.setattr(build_index, "run_index_rollback", fake_run_index_rollback)
    monkeypatch.setattr(build_index, "build_report", forbidden_build_report)
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    expected_output = (
        '{"active_unchanged": true, "candidate_version": "v4-bad", '
        '"detail": "caf\\u00e9", "eval_pass": true, "promoted": false, '
        '"restored_current": true, "rollback_to": "v2"}\n'
    )
    payloads = [
        ("--inject-validation-failure", True),
        ("--verify-active-unchanged", False),
        ("--rollback-to-previous", False),
        ("--restore-current", False),
    ]
    for live_flag, expected_inject in payloads:
        rollback_calls.clear()
        adapter_calls.clear()
        base = [
            "--index-version",
            "v4-bad",
            "--previous-good",
            "v2",
            "--output",
            "rollback.json",
            "--chat-base-url",
            "https://chat.example.com",
            "--postgres-dsn",
            "postgresql://explicit/db",
            live_flag,
        ]
        if build_index.main(base) != 0:
            raise AssertionError("rollback command failed")
        assert adapter_calls == ["postgresql://explicit/db"]
        assert len(rollback_calls) == 1
        adapter, candidate_version, previous_good, eval_fn, inject = rollback_calls[0]
        assert isinstance(adapter, FakeFeastPostgresAdapter)
        assert adapter.dsn == "postgresql://explicit/db"
        assert candidate_version == "v4-bad"
        assert previous_good == "v2"
        assert inject is expected_inject
        response_requests.clear()
        assert eval_fn() == {"pass": True, "probes": 2}
        assert response_requests == [
            (
                "https://chat.example.com/chat",
                b'{"prompt": "Summarize order status."}',
                30,
            ),
            (
                "https://chat.example.com/chat",
                b'{"prompt": "What is the returns policy?"}',
                30,
            ),
        ]
        assert Path("rollback.json").read_text(encoding="utf-8") == expected_output
        assert capsys.readouterr().out == (
            '{"index_rollback": "rollback.json", "live_execution": true}\n'
        )


def test_main_rollback_env_dsn_and_nested_output(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        build_index,
        "os",
        SimpleNamespace(environ={"EDAI2_POSTGRES_DSN": "postgresql://env/db"}),
    )
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    adapters = []

    class FakeFeastPostgresAdapter:
        def __init__(self, *, dsn):
            self.dsn = dsn
            adapters.append(self)

    def fake_run_index_rollback(
        *,
        adapter,
        candidate_version,
        previous_good,
        eval_fn,
        inject_validation_failure,
    ):
        assert eval_fn is not None
        return {"rollback_to": previous_good, "candidate_version": candidate_version}

    _install_module(
        monkeypatch,
        "vina_bim_shop.llm.adapters.feast_postgres",
        FeastPostgresAdapter=FakeFeastPostgresAdapter,
    )
    monkeypatch.setattr(build_index, "run_index_rollback", fake_run_index_rollback)
    async def forbidden_build_report(args):
        raise AssertionError("default build_report branch is not expected")

    monkeypatch.setattr(build_index, "build_report", forbidden_build_report)
    output = tmp_path / "nested" / "rollback.json"
    assert (
        build_index.main(
            [
                "--verify-active-unchanged",
                "--index-version",
                "v4-bad",
                "--previous-good",
                "v2",
                "--output",
                str(output),
                "--chat-base-url",
                "https://chat.example.com",
            ]
        )
        == 0
    )
    assert [adapter.dsn for adapter in adapters] == ["postgresql://env/db"]
    assert output.read_text(encoding="utf-8") == (
        '{"candidate_version": "v4-bad", "rollback_to": "v2"}\n'
    )


def test_main_rollback_requires_dsn(build_index, monkeypatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(build_index, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    adapter_calls = []

    async def forbidden_build_report(args):
        raise AssertionError("default build_report branch is not expected")

    monkeypatch.setattr(build_index, "build_report", forbidden_build_report)

    class FakeFeastPostgresAdapter:
        def __init__(self, *, dsn):
            adapter_calls.append(dsn)

    _install_module(
        monkeypatch,
        "vina_bim_shop.llm.adapters.feast_postgres",
        FeastPostgresAdapter=FakeFeastPostgresAdapter,
    )
    with pytest.raises(SystemExit) as caught:
        build_index.main(
            [
                "--verify-active-unchanged",
                "--index-version",
                "v4-bad",
                "--previous-good",
                "v2",
                "--output",
                "rollback.json",
                "--chat-base-url",
                "https://chat.example.com",
            ]
        )
    assert (
        caught.value.code
        == "live index rollback requires --postgres-dsn or EDAI2_POSTGRES_DSN"
    )
    assert adapter_calls == []


def test_main_default_build_report_branch(
    build_index, monkeypatch, capsys, tmp_path: Path
) -> None:
    calls = []
    payload = {"z": 1, "a": "café"}

    async def fake_build_report(args):
        calls.append(args)
        return payload

    monkeypatch.setattr(build_index, "build_report", fake_build_report)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    argv = [
        "--mode",
        "candidate",
        "--source-root",
        str(tmp_path),
        "--index-version",
        "dry-v1",
        "--index-purpose",
        "canonical-evidence",
        "--dry-run",
    ]
    assert build_index.main(argv) == 0
    assert len(calls) == 1
    assert vars(calls[0]) == {
        "mode": "candidate",
        "index_version": "dry-v1",
        "readback": False,
        "section03_manifest": None,
        "effective_at": None,
        "index_purpose": "canonical-evidence",
        "trigger_airflow": False,
        "dag_id": None,
        "reject_index_purpose": None,
        "reject_index_version_prefix": None,
        "reject_index_version": None,
        "reject_bootstrap_artifact_reuse": False,
        "bootstrap_evidence": None,
        "wait": False,
        "promote_if_gates": False,
        "verify_datahub": False,
        "commit_sha": None,
        "airflow_url": None,
        "airflow_auth_env": None,
        "datahub_url": None,
        "dag_result": None,
        "source_root": tmp_path,
        "dry_run": True,
        "serve": False,
        "kubeconfig": None,
        "context": None,
        "inject_validation_failure": False,
        "verify_active_unchanged": False,
        "rollback_to_previous": False,
        "previous_good": None,
        "restore_current": False,
        "output": None,
        "chat_base_url": None,
        "postgres_dsn": None,
        "operations": False,
    }
    assert capsys.readouterr().out == '{"a":"café","z":1}\n'
