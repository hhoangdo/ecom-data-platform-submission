import subprocess
import sys
from pathlib import Path


def test_generator_cli_runs_smoke_full_mode(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]

    completed = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "generate" / "run_generator.py"),
            "--config",
            str(repo_root / "configs" / "generator" / "base.yaml"),
            "--scale",
            "smoke",
            "--mode",
            "full",
            "--clean",
            "--seed",
            "77",
            "--raw-root",
            str(tmp_path / "raw"),
            "--evidence-root",
            str(tmp_path / "evidence"),
        ],
        cwd=repo_root,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert "Generated Section 01 data" in completed.stdout
    assert "Section 03 evidence:" in completed.stdout
    assert (tmp_path / "raw" / "orders").exists()
    assert not (tmp_path / "raw" / "stream_events").exists()
    assert (tmp_path / "raw" / "kafka_topics" / "commerce_events" / "events.jsonl").is_file()
    assert (tmp_path / "evidence" / "run_manifest.json").is_file()
    candidate = tmp_path / "evidence" / "section03" / "section03_candidate_manifest.json"
    assert str(candidate) in completed.stdout
    assert candidate.is_file()

    import pyarrow as pa
    import pyarrow.parquet as parquet

    shipments = parquet.read_table(tmp_path / "raw" / "shipments" / "part-000.parquet")
    for field in ("handoff_ts", "estimated_delivery_ts"):
        assert shipments.schema.field(field).type == pa.timestamp("us")
        assert 0 < shipments[field].null_count < shipments.num_rows



def test_raw_parquet_uses_microsecond_timestamps(tmp_path: Path) -> None:
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as parquet

    from vina_bim_shop.generators.writer import write_raw_outputs

    value = pd.Timestamp("2026-05-01 23:58:00.123456")
    orders = pd.DataFrame({"order_timestamp": pd.Series([value], dtype="datetime64[ns]")})
    write_raw_outputs(tmp_path, {"orders": orders}, {})

    path = tmp_path / "orders" / "part-000.parquet"
    assert parquet.read_schema(path).field("order_timestamp").type == pa.timestamp("us")
    assert parquet.read_table(path)["order_timestamp"][0].as_py() == value
