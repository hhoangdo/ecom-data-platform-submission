from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]


def _load_script():
    path = ROOT / "scripts/qa/verify_edai2_test_scope.py"
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t.t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    (tmp_path / "src/vina_bim_shop").mkdir(parents=True)
    (tmp_path / "src/vina_bim_shop/a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/t.py").write_text("y = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "one"], cwd=tmp_path, check=True)
    (tmp_path / "src/vina_bim_shop/a.py").write_text("x = 2\n", encoding="utf-8")
    (tmp_path / "src/vina_bim_shop/generated").mkdir()
    (tmp_path / "src/vina_bim_shop/generated/b.py").write_text("z = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "two"], cwd=tmp_path, check=True)
    return tmp_path


def test_derive_scope_keeps_only_changed_production_python() -> None:
    """Generated, vendor, and test files can never enter the denominator."""
    scope_mod = _load_script()
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(Path(tmp))
        base = subprocess.run(["git", "rev-parse", "HEAD~1"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
        scope = scope_mod.derive_scope(
            repo, base, head, ROOT / "configs/llm/test_scope.yaml"
        )
        assert scope["files"] == ["src/vina_bim_shop/a.py"]
        assert set(scope["hashes"]) == {"src/vina_bim_shop/a.py"}
        assert all(len(value) == 64 for value in scope["hashes"].values())


def test_derive_scope_rejects_unknown_ref() -> None:
    scope_mod = _load_script()
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(Path(tmp))
        with pytest.raises(ValueError, match="ref"):
            scope_mod.derive_scope(repo, "0" * 40, "HEAD", ROOT / "configs/llm/test_scope.yaml")


def test_working_tree_scope_records_untracked_code_and_excluded_paths(tmp_path: Path) -> None:
    scope_mod = _load_script()
    repo = _git_repo(tmp_path)
    package = repo / "src/vina_bim_shop/llm"
    package.mkdir()
    (package / "new.py").write_text("def added():\n    return 1\n", encoding="utf-8")
    config = ROOT / "configs/llm/test_scope.yaml"
    scope = scope_mod.working_tree_scope(repo, "HEAD~1", config)
    target = "src/vina_bim_shop/llm/new.py"
    assert scope["files"] == [target]
    assert scope["mutation_patterns"] == ["vina_bim_shop.llm.new.x_added__mutmut_*"]
    assert len(scope["hashes"][target]) == 64
    assert scope["excluded"]["src/vina_bim_shop/a.py"]
    assert scope["excluded"]["src/vina_bim_shop/generated/b.py"]


def test_mutation_scratch_keeps_the_authored_mutmut_contract(tmp_path: Path) -> None:
    import tomllib

    scope_mod = _load_script()
    (tmp_path / "repo").mkdir()
    repo = _git_repo(tmp_path / "repo")
    authored = {
        "paths_to_mutate": ["src/vina_bim_shop/llm"],
        "pytest_add_cli_args_test_selection": scope_mod.MUTATION_TEST_SELECTION,
    }
    (repo / "pyproject.toml").write_text(
        "[project]\nname = 'x'\n\n[tool.mutmut]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in authored.items()),
        encoding="utf-8",
    )
    (repo / "ci").mkdir()
    (repo / "ci/Jenkinsfile").write_text("pipeline {}\n", encoding="utf-8")
    config = tmp_path / "scope.yaml"
    config.write_text("v2: {fixture_paths: []}\n", encoding="utf-8")
    scratch = tmp_path / "scratch"
    scope = {"files": ["src/vina_bim_shop/a.py"], "hashes": {}, "mutation_patterns": ["vina_bim_shop.a.x_f__mutmut_*"]}
    scope_mod._prepare_mutation_scratch(repo, scratch, scope, config)
    mutmut = tomllib.loads((scratch / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    assert {key: mutmut[key] for key in authored} == authored
    assert mutmut["only_mutate"] == scope["files"]
    assert scope_mod.OFFLINE_FILTER in (scratch / "mutation-addopts.txt").read_text(encoding="utf-8")
    assert "ci" in mutmut["also_copy"] and (scratch / "ci/Jenkinsfile").is_file()
    # Prepared on Windows but read by Linux, where a trailing CR breaks every target name.
    assert (scratch / "mutation-targets.txt").read_bytes() == b"vina_bim_shop.a.x_f__mutmut_*\n"


def test_write_coverage_report_enforces_fail_under() -> None:
    scope_mod = _load_script()
    import tempfile

    coverage_data = {
        "files": {"src/vina_bim_shop/llm/x.py": {"summary": {"percent_covered": 95.0}}},
        "totals": {"percent_covered": 95.0},
    }
    scope = {"files": ["src/vina_bim_shop/llm/x.py"], "hashes": {"src/vina_bim_shop/llm/x.py": "a" * 64}}
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "coverage.json"
        assert scope_mod.write_coverage_report(coverage_data, scope, output, 91) == 95.0
        assert json.loads(output.read_text(encoding="utf-8"))["percent"] == 95.0
        with pytest.raises(ValueError, match="coverage"):
            scope_mod.write_coverage_report(coverage_data, scope, output, 96)


def test_write_mutation_report_rejects_unknown_and_zero_denominator() -> None:
    scope_mod = _load_script()
    import tempfile

    scope = {"files": ["src/vina_bim_shop/llm/x.py"], "hashes": {}}
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "mutation.json"
        good = "x.py:1: killed\nx.py:2: survived\nx.py:3: killed\nx.py:4: killed\nx.py:5: killed\nx.py:6: killed\n"
        assert scope_mod.write_mutation_report(scope, good, output, 0.80, ["mutmut", "run"])["score"] == pytest.approx(5 / 6)
        with pytest.raises(ValueError, match="unknown"):
            scope_mod.write_mutation_report(scope, "x.py:1: vaporized\n", output, 0.80, ["mutmut"])
        with pytest.raises(ValueError, match="denominator"):
            scope_mod.write_mutation_report(scope, "\n", output, 0.80, ["mutmut"])
