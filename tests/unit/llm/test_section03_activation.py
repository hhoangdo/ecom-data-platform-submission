"""Offline unit tests for the Section 03 activation adapter and loader wiring."""

from __future__ import annotations

import csv
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from vina_bim_shop.llm.adapters import section03_activation
from vina_bim_shop.llm.adapters.feast_online import (
    CUSTOMER_AMOUNTS,
    CUSTOMER_COUNTS,
    CUSTOMER_SERVICE,
    CUSTOMER_VIEW,
)
from vina_bim_shop.llm.adapters.feast_postgres import FeastPostgresAdapter, Section03AdapterError
from vina_bim_shop.llm.adapters.section03_activation import (
    MARKER_KEY,
    MARKER_SERVICE,
    MARKER_TAG,
    READBACK_BATCH,
    Section03Stores,
    _valkey_client,
    create_adapter,
)
from vina_bim_shop.llm.section03_ingestion import (
    Section03ActivationError,
    Section03ActivationReport,
    Section03Loader,
    VerifiedSection03,
)

TRAINING_FIELDS = (
    "id",
    "event_timestamp",
    "label",
    "f_customer_total_orders_90d",
    "f_customer_paid_revenue_90d",
    "f_customer_avg_order_value_90d",
    "f_customer_distinct_categories_90d",
    "f_stream_views_60m",
    "f_stream_add_to_cart_60m",
    "f_stream_checkout_started_60m",
    "f_stream_order_placed_60m",
    "f_stream_cart_to_purchase_ratio_60m",
    "created",
)
HEALTH_FIELDS = (
    "monitoring_date",
    "feature_name",
    "window_days",
    "baseline_date",
    "customer_count",
    "mean_value",
    "stddev_value",
    "psi_vs_baseline",
    "drift_status",
    "warning_flag",
    "alert_flag",
)
CUSTOMER_FIELDS = ("id", "event_timestamp", "created", *CUSTOMER_COUNTS, *CUSTOMER_AMOUNTS)
PRIOR = "b" * 64
TARGET = "a" * 64


@pytest.fixture(autouse=True)
def _stub_missing_psycopg_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Feast's PostgreSQL source imports psycopg_pool, which is absent in this offline venv."""
    import importlib.util

    if importlib.util.find_spec("psycopg_pool") is not None:
        return
    module = ModuleType("psycopg_pool")
    module.AsyncConnectionPool = object  # type: ignore[attr-defined]
    module.ConnectionPool = object  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "psycopg_pool", module)


def _training_rows(count: int) -> list[dict[str, str]]:
    rows = []
    for index in range(count):
        rows.append(
            {
                "id": f"CUS-{index:04d}",
                "event_timestamp": "2025-03-01T00:00:00Z",
                "label": str(index % 2),
                "f_customer_total_orders_90d": str(5 + index),
                "f_customer_paid_revenue_90d": f"{100.0 + index:.2f}",
                "f_customer_avg_order_value_90d": f"{20.0 + index:.2f}",
                "f_customer_distinct_categories_90d": str(2 + index % 3),
                "f_stream_views_60m": str(10 + index),
                "f_stream_add_to_cart_60m": str(2 + index),
                "f_stream_checkout_started_60m": str(1 + index),
                "f_stream_order_placed_60m": str(index),
                "f_stream_cart_to_purchase_ratio_60m": "0.5",
                "created": "2025-02-28T00:00:00Z",
            }
        )
    return rows


def _health_rows() -> list[dict[str, str]]:
    return [
        {
            "monitoring_date": "2025-03-01",
            "feature_name": "f_customer_order_frequency_7d",
            "window_days": "7",
            "baseline_date": "2025-01-01",
            "customer_count": "100",
            "mean_value": "1.5",
            "stddev_value": "0.5",
            "psi_vs_baseline": "0.05",
            "drift_status": "stable",
            "warning_flag": "false",
            "alert_flag": "false",
        }
    ]


def _verified(
    tmp_path: Path,
    manifest_sha256: str,
    training_rows: list[dict[str, str]],
    health_rows: list[dict[str, str]],
) -> VerifiedSection03:
    root = tmp_path / manifest_sha256[:8]
    root.mkdir(parents=True, exist_ok=True)
    training_path = root / "ml_customer_features.csv"
    health_path = root / "feature_health_daily.csv"
    with training_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=TRAINING_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(training_rows)
    with health_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=HEALTH_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(health_rows)
    manifest = {
        "section": "03_data_generator_improvement",
        "schema_version": 1,
        "consumer_contract": {
            "label": {"path": "ml_customer_label.csv", "sha256": "1" * 64},
            "training_join": {
                "path": training_path.name,
                "sha256": "2" * 64,
                "feature_cutoff_ts": "2025-03-01T00:00:00Z",
            },
            "feature_health": {
                "path": health_path.name,
                "sha256": "3" * 64,
                "baseline_date": "2025-01-01",
            },
        },
    }
    return VerifiedSection03(
        manifest=manifest,
        manifest_sha256=manifest_sha256,
        training_count=len(training_rows),
        health_count=len(health_rows),
        training_path=training_path,
        health_path=health_path,
    )


def _stub_verify_only(monkeypatch: pytest.MonkeyPatch, verified: VerifiedSection03) -> None:
    monkeypatch.setattr(Section03Loader, "verify_only", lambda self: verified)


class FakePostgresState:
    def __init__(self) -> None:
        self.active: str | None = None
        self.versions: dict[str, dict[str, Any]] = {}
        self.training_rows: dict[str, list[dict[str, Any]]] = {}
        self.health_rows: dict[str, list[dict[str, Any]]] = {}
        self.statements: list[tuple[str, Any]] = []
        self.writes: list[tuple[str, Any]] = []

    def seed_bundle(
        self,
        verified: VerifiedSection03,
        training_rows: list[dict[str, str]],
        health_rows: list[dict[str, str]],
    ) -> None:
        consumer = verified.manifest["consumer_contract"]
        self.versions[verified.manifest_sha256] = {
            "manifest_sha256": verified.manifest_sha256,
            "label_sha256": consumer["label"]["sha256"],
            "training_sha256": consumer["training_join"]["sha256"],
            "health_sha256": consumer["feature_health"]["sha256"],
            "feature_cutoff": consumer["training_join"]["feature_cutoff_ts"],
            "baseline_date": consumer["feature_health"]["baseline_date"],
            "training_count": verified.training_count,
            "health_count": verified.health_count,
        }
        self.training_rows[verified.manifest_sha256] = [dict(row) for row in training_rows]
        self.health_rows[verified.manifest_sha256] = [dict(row) for row in health_rows]


class FakePostgresConnection:
    def __init__(self, state: FakePostgresState) -> None:
        self.state = state
        self._rows: list[dict[str, Any]] = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def execute(self, sql: str, parameters: Any = None):
        flat = " ".join(sql.split())
        if isinstance(parameters, tuple):
            assert flat.count("%s") == len(parameters), "placeholder count differs from parameters"
        self.state.statements.append((flat, parameters))
        if flat.startswith(("INSERT ", "UPDATE ", "DELETE ")):
            self.state.writes.append((flat, parameters))
        self._rows = []
        if flat.startswith("SELECT pg_advisory_xact_lock"):
            return self
        if flat.startswith("INSERT INTO edai2_section03_version"):
            metadata = dict(
                zip(
                    (
                        "manifest_sha256",
                        "label_sha256",
                        "training_sha256",
                        "health_sha256",
                        "feature_cutoff",
                        "baseline_date",
                        "training_count",
                        "health_count",
                    ),
                    parameters,
                    strict=True,
                )
            )
            self.state.versions.setdefault(parameters[0], metadata)
        elif flat.startswith("INSERT INTO edai2_section03_training_row"):
            assert isinstance(parameters, dict)
            manifest = parameters["manifest"]
            row = {key: value for key, value in parameters.items() if key != "manifest"}
            existing = self.state.training_rows.setdefault(manifest, [])
            if all(item["id"] != row["id"] for item in existing):
                existing.append(row)
        elif flat.startswith("INSERT INTO edai2_section03_health_row"):
            assert isinstance(parameters, dict)
            manifest = parameters["manifest"]
            row = {key: value for key, value in parameters.items() if key != "manifest"}
            existing = self.state.health_rows.setdefault(manifest, [])
            if all(item["monitoring_date"] != row["monitoring_date"] for item in existing):
                existing.append(row)
        elif flat.startswith("SELECT COUNT(*) AS row_count FROM edai2_section03_training_row"):
            manifest = parameters[0]
            self._rows = [{"row_count": len(self.state.training_rows.get(manifest, []))}]
        elif flat.startswith("SELECT COUNT(*) AS row_count FROM edai2_section03_health_row"):
            manifest = parameters[0]
            self._rows = [{"row_count": len(self.state.health_rows.get(manifest, []))}]
        elif flat.startswith("SELECT manifest_sha256, label_sha256"):
            manifest = parameters[0]
            metadata = self.state.versions.get(manifest)
            self._rows = [] if metadata is None else [dict(metadata)]
        elif flat.startswith("SELECT manifest_sha256 FROM edai2_section03_version"):
            manifest = parameters[0]
            self._rows = (
                [{"manifest_sha256": manifest}] if manifest in self.state.versions else []
            )
        elif flat.startswith("SELECT manifest_sha256 FROM edai2_section03_active_version"):
            self._rows = (
                [] if self.state.active is None else [{"manifest_sha256": self.state.active}]
            )
        elif flat.startswith("UPDATE edai2_section03_active_version"):
            if "IS NOT DISTINCT FROM" in flat:
                next_hash, previous = parameters
                if self.state.active == previous:
                    self.state.active = next_hash
                    self._rows = [{"manifest_sha256": next_hash}]
            else:
                (self.state.active,) = parameters
        elif "FROM edai2_section03_training_row WHERE manifest_sha256 = %s ORDER BY id" in flat:
            selected = flat[len("SELECT "):flat.index(" FROM edai2_section03_training_row")].split(", ")
            manifest = parameters[0]
            rows = sorted(
                self.state.training_rows.get(manifest, []), key=lambda row: row["id"]
            )
            self._rows = [{name: row[name] for name in selected} for row in rows]
        else:
            raise AssertionError(f"unexpected SQL: {flat}")
        return self

    async def fetchall(self):
        return self._rows

    async def close(self) -> None:
        return None


class FakeValkey:
    def __init__(self, initial: str | None = None) -> None:
        self.data: dict[str, str] = {}
        if initial is not None:
            self.data[MARKER_KEY] = initial
        self.calls: list[tuple[Any, ...]] = []

    def get(self, key: str) -> str | None:
        self.calls.append(("get", key))
        return self.data.get(key)

    def set(self, key: str, value: str) -> None:
        self.calls.append(("set", key, value))
        self.data[key] = value

    def delete(self, key: str) -> None:
        self.calls.append(("delete", key))
        self.data.pop(key, None)

    @property
    def mutations(self) -> list[tuple[Any, ...]]:
        return [call for call in self.calls if call[0] in {"set", "delete"}]

    @property
    def set_values(self) -> list[str]:
        return [call[2] for call in self.calls if call[0] == "set"]


class FakeOnlineStore:
    def __init__(self) -> None:
        self.services: dict[str, Any] = {}
        self.calls: list[tuple[str, Any]] = []
        self.applied: list[list[Any]] = []
        self.online_rows: dict[str, dict[str, Any]] = {}
        self.write_calls: list[tuple[str, Any, bool]] = []
        self.fail_marker_apply_for: str | None = None

    def apply(self, objects: list[Any]) -> None:
        names = [getattr(obj, "name", None) for obj in objects]
        self.calls.append(("apply", names))
        self.applied.append(list(objects))
        for obj in objects:
            name = getattr(obj, "name", None)
            tags = getattr(obj, "tags", {}) or {}
            if (
                name == MARKER_SERVICE
                and self.fail_marker_apply_for is not None
                and tags.get(MARKER_TAG) == self.fail_marker_apply_for
            ):
                raise RuntimeError("Feast apply failed")
            if name in {MARKER_SERVICE, CUSTOMER_SERVICE}:
                self.services[name] = obj

    def get_feature_service(self, name: str) -> Any:
        from feast.errors import FeatureServiceNotFoundException

        self.calls.append(("get_feature_service", name))
        service = self.services.get(name)
        if service is None:
            raise FeatureServiceNotFoundException(name)
        return service

    def delete_feature_service(self, name: str) -> None:
        self.calls.append(("delete_feature_service", name))
        self.services.pop(name, None)

    def write_to_online_store(self, view: str, frame: Any, transform_on_write: bool = True) -> None:
        assert view == CUSTOMER_VIEW
        self.calls.append(("write_to_online_store", view))
        self.write_calls.append((view, frame.copy(), transform_on_write))
        for record in frame.to_dict("records"):
            self.online_rows[record["id"]] = record

    @property
    def mutations(self) -> list[tuple[str, Any]]:
        return [
            call
            for call in self.calls
            if call[0] in {"apply", "delete_feature_service", "write_to_online_store"}
        ]


class FakeOnline:
    def __init__(self) -> None:
        self.store = FakeOnlineStore()
        self.readback_batches: list[list[str]] = []
        self.corrupt_manifest: str | None = None
        self.corrupt_mode: str | None = None

    def seed(self, manifest_sha256: str, training_rows: list[dict[str, str]]) -> None:
        self.store.services[MARKER_SERVICE] = SimpleNamespace(
            name=MARKER_SERVICE, tags={MARKER_TAG: manifest_sha256}
        )
        for row in training_rows:
            record = {name: row[name] for name in CUSTOMER_FIELDS}
            record[MARKER_TAG] = manifest_sha256
            record["observed_at"] = row["event_timestamp"]
            self.store.online_rows[row["id"]] = record

    def customers(self, customer_ids: list[str]) -> list[dict[str, Any]]:
        ids = list(customer_ids)
        self.readback_batches.append(ids)
        rows = []
        for customer_id in ids:
            row = self.store.online_rows.get(customer_id)
            if row is None:
                continue
            if row.get(MARKER_TAG) == self.corrupt_manifest:
                if self.corrupt_mode == "missing_customer" and customer_id == ids[-1]:
                    continue
                if self.corrupt_mode == "wrong_value":
                    row = {**row, "f_customer_total_orders_90d": "wrong-value"}
                elif self.corrupt_mode == "wrong_marker":
                    row = {**row, MARKER_TAG: "wrong-manifest"}
            rows.append(dict(row))
        return rows


def _stores_and_adapter(
    state: FakePostgresState, online: FakeOnline, valkey: FakeValkey
) -> tuple[Section03Stores, FeastPostgresAdapter]:
    stores = Section03Stores(
        FeastPostgresAdapter(connection_factory=lambda: FakePostgresConnection(state)),
        online,
        valkey,
    )
    adapter = FeastPostgresAdapter(
        connection_factory=lambda: FakePostgresConnection(state),
        feast_apply=stores.apply_feast,
        valkey_materialize=stores.materialize_valkey,
        feast_fingerprint=stores.feast_fingerprint,
        valkey_fingerprint=stores.valkey_fingerprint,
    )
    return stores, adapter


def _seed_prior(
    state: FakePostgresState,
    online: FakeOnline,
    valkey: FakeValkey,
    verified: VerifiedSection03,
    training_rows: list[dict[str, str]],
    health_rows: list[dict[str, str]],
) -> None:
    state.seed_bundle(verified, training_rows, health_rows)
    state.active = verified.manifest_sha256
    online.seed(verified.manifest_sha256, training_rows)
    valkey.data[MARKER_KEY] = verified.manifest_sha256


def test_activation_contract_constants() -> None:
    assert MARKER_SERVICE == "section03_active_bundle"
    assert MARKER_TAG == "manifest_sha256"
    assert MARKER_KEY == "edai2:section03:active_manifest_sha256"
    assert READBACK_BATCH == 1000


@pytest.mark.asyncio
async def test_activation_from_no_prior_bundle_sets_both_markers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rows = _training_rows(2)
    health = _health_rows()
    verified = _verified(tmp_path, TARGET, rows, health)
    _stub_verify_only(monkeypatch, verified)
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey()
    _, adapter = _stores_and_adapter(state, online, valkey)

    report = await Section03Loader(tmp_path / "manifest.json").activate(adapter)

    assert report == Section03ActivationReport(
        "activated",
        TARGET,
        None,
        TARGET,
        f"feast:{TARGET}",
        f"valkey:{TARGET}",
        2,
        1,
        "not_required",
    )
    assert state.active == TARGET
    assert online.store.services[MARKER_SERVICE].tags == {MARKER_TAG: TARGET}
    assert valkey.data == {MARKER_KEY: TARGET}
    assert valkey.set_values == [TARGET]
    assert await adapter.fingerprint() == (TARGET, f"feast:{TARGET}", f"valkey:{TARGET}")
    assert online.readback_batches == [["CUS-0000", "CUS-0001"]]
    assert ("get_feature_service", CUSTOMER_SERVICE) in online.store.calls
    view, frame, transform_on_write = online.store.write_calls[0]
    assert view == CUSTOMER_VIEW
    assert transform_on_write is False
    assert list(frame["manifest_sha256"]) == [TARGET, TARGET]
    assert "observed_at" in frame.columns


@pytest.mark.asyncio
async def test_second_activation_is_noop_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rows = _training_rows(2)
    health = _health_rows()
    verified = _verified(tmp_path, TARGET, rows, health)
    _stub_verify_only(monkeypatch, verified)
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey()
    _, adapter = _stores_and_adapter(state, online, valkey)
    loader = Section03Loader(tmp_path / "manifest.json")

    first = await loader.activate(adapter)
    assert first.status == "activated"
    state_writes = len(state.writes)
    online_mutations = len(online.store.mutations)
    online_writes = len(online.store.write_calls)
    valkey_mutations = len(valkey.mutations)
    valkey_sets = list(valkey.set_values)

    second = await loader.activate(adapter)

    assert second == Section03ActivationReport(
        "noop",
        TARGET,
        TARGET,
        TARGET,
        f"feast:{TARGET}",
        f"valkey:{TARGET}",
        2,
        1,
        "not_required",
    )
    assert len(state.writes) == state_writes
    assert len(online.store.mutations) == online_mutations
    assert len(online.store.write_calls) == online_writes
    assert len(valkey.mutations) == valkey_mutations
    assert valkey.set_values == valkey_sets
    assert state.active == TARGET
    assert valkey.data == {MARKER_KEY: TARGET}


@pytest.mark.asyncio
@pytest.mark.parametrize("corruption", ["wrong_value", "missing_customer", "wrong_marker"])
async def test_readback_mismatch_never_sets_target_marker_and_restores_prior(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, corruption: str
) -> None:
    prior_rows = _training_rows(2)
    target_rows = _training_rows(2)
    health = _health_rows()
    prior_verified = _verified(tmp_path, PRIOR, prior_rows, health)
    target_verified = _verified(tmp_path, TARGET, target_rows, health)
    _stub_verify_only(monkeypatch, target_verified)
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey()
    _seed_prior(state, online, valkey, prior_verified, prior_rows, health)
    online.corrupt_manifest = TARGET
    online.corrupt_mode = corruption
    _, adapter = _stores_and_adapter(state, online, valkey)

    with pytest.raises(Section03ActivationError, match="Valkey customer rows differ") as error:
        await Section03Loader(tmp_path / "manifest.json").activate(adapter)

    assert isinstance(error.value.original, Section03AdapterError)
    assert str(error.value.original) == "Valkey customer rows differ from the staged Section 03 bundle"
    assert error.value.rollback is None
    assert error.value.rollback_status == "restored"
    assert error.value.before_manifest_sha256 == PRIOR
    assert error.value.after_manifest_sha256 == PRIOR
    assert error.value.feast_fingerprint == f"feast:{PRIOR}"
    assert error.value.valkey_fingerprint == f"valkey:{PRIOR}"
    assert error.value.rollback_fingerprints == (PRIOR, f"feast:{PRIOR}", f"valkey:{PRIOR}")
    assert error.value.training_count == 2
    assert error.value.health_count == 1
    assert TARGET not in valkey.set_values
    assert valkey.set_values == [PRIOR]
    assert state.active == PRIOR
    assert valkey.data == {MARKER_KEY: PRIOR}
    assert online.store.services[MARKER_SERVICE].tags == {MARKER_TAG: PRIOR}
    assert {row[MARKER_TAG] for row in online.store.online_rows.values()} == {PRIOR}
    assert await adapter.fingerprint() == (PRIOR, f"feast:{PRIOR}", f"valkey:{PRIOR}")


@pytest.mark.asyncio
async def test_rollback_to_no_prior_bundle_reports_none_fingerprints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rows = _training_rows(1)
    health = _health_rows()
    verified = _verified(tmp_path, TARGET, rows, health)
    _stub_verify_only(monkeypatch, verified)
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey()
    online.corrupt_manifest = TARGET
    online.corrupt_mode = "wrong_value"
    _, adapter = _stores_and_adapter(state, online, valkey)

    with pytest.raises(Section03ActivationError, match="Valkey customer rows differ") as error:
        await Section03Loader(tmp_path / "manifest.json").activate(adapter)

    assert error.value.rollback is None
    assert error.value.rollback_status == "restored"
    assert error.value.before_manifest_sha256 is None
    assert error.value.after_manifest_sha256 is None
    assert error.value.feast_fingerprint == "feast:None"
    assert error.value.valkey_fingerprint == "valkey:None"
    assert error.value.rollback_fingerprints == (None, "feast:None", "valkey:None")
    assert state.active is None
    assert MARKER_SERVICE not in online.store.services
    assert valkey.data == {}
    assert valkey.set_values == []
    assert ("delete_feature_service", MARKER_SERVICE) in online.store.calls
    assert await adapter.fingerprint() == (None, "feast:None", "valkey:None")


@pytest.mark.asyncio
async def test_materialize_valkey_rejects_no_staged_rows() -> None:
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey(initial=PRIOR)
    stores = Section03Stores(
        FeastPostgresAdapter(connection_factory=lambda: FakePostgresConnection(state)),
        online,
        valkey,
    )

    with pytest.raises(Section03AdapterError, match="no staged customer rows"):
        await stores.materialize_valkey(TARGET)

    assert valkey.data == {}
    assert valkey.mutations == [("delete", MARKER_KEY)]
    assert online.store.write_calls == []
    assert valkey.set_values == []


@pytest.mark.asyncio
async def test_readback_spans_more_than_one_batch_of_one_thousand(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rows = _training_rows(1001)
    health = _health_rows()
    verified = _verified(tmp_path, TARGET, rows, health)
    _stub_verify_only(monkeypatch, verified)
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey()
    _, adapter = _stores_and_adapter(state, online, valkey)

    report = await Section03Loader(tmp_path / "manifest.json").activate(adapter)

    assert report.status == "activated"
    assert report.training_count == 1001
    assert [len(batch) for batch in online.readback_batches] == [1000, 1]
    assert online.readback_batches[0][0] == "CUS-0000"
    assert online.readback_batches[0][-1] == "CUS-0999"
    assert online.readback_batches[1] == ["CUS-1000"]
    assert valkey.set_values == [TARGET]
    assert valkey.data[MARKER_KEY] == TARGET
    assert await adapter.fingerprint() == (TARGET, f"feast:{TARGET}", f"valkey:{TARGET}")


@pytest.mark.asyncio
async def test_feast_apply_failure_restores_prior_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prior_rows = _training_rows(2)
    target_rows = _training_rows(2)
    health = _health_rows()
    prior_verified = _verified(tmp_path, PRIOR, prior_rows, health)
    target_verified = _verified(tmp_path, TARGET, target_rows, health)
    _stub_verify_only(monkeypatch, target_verified)
    state = FakePostgresState()
    online = FakeOnline()
    valkey = FakeValkey()
    _seed_prior(state, online, valkey, prior_verified, prior_rows, health)
    online.store.fail_marker_apply_for = TARGET
    _, adapter = _stores_and_adapter(state, online, valkey)

    with pytest.raises(Section03ActivationError, match="Feast apply failed") as error:
        await Section03Loader(tmp_path / "manifest.json").activate(adapter)

    assert isinstance(error.value.original, RuntimeError)
    assert str(error.value.original) == "Feast apply failed"
    assert error.value.rollback is None
    assert error.value.rollback_status == "restored"
    assert error.value.before_manifest_sha256 == PRIOR
    assert error.value.after_manifest_sha256 == PRIOR
    assert error.value.feast_fingerprint == f"feast:{PRIOR}"
    assert error.value.valkey_fingerprint == f"valkey:{PRIOR}"
    assert error.value.rollback_fingerprints == (PRIOR, f"feast:{PRIOR}", f"valkey:{PRIOR}")
    assert state.active == PRIOR
    assert online.store.services[MARKER_SERVICE].tags == {MARKER_TAG: PRIOR}
    assert valkey.data == {MARKER_KEY: PRIOR}
    assert TARGET not in valkey.set_values
    assert valkey.set_values == [PRIOR]
    assert {row[MARKER_TAG] for row in online.store.online_rows.values()} == {PRIOR}
    assert await adapter.fingerprint() == (PRIOR, f"feast:{PRIOR}", f"valkey:{PRIOR}")


def test_create_adapter_wires_environment_dsn_repo_and_valkey_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dsn = "postgresql://section03@db:5432/edai2"
    repo = "/srv/feast-repo"
    valkey_url = "valkey-host:6379"
    monkeypatch.setenv("EDAI2_POSTGRES_DSN", dsn)
    monkeypatch.setenv("EDAI2_FEAST_REPO", repo)
    monkeypatch.setenv("EDAI2_VALKEY_URL", valkey_url)
    online = FakeOnline()
    client = FakeValkey()
    captured: dict[str, str] = {}

    def online_factory(received_repo: str) -> FakeOnline:
        captured["repo"] = received_repo
        return online

    def valkey_client(received_url: str) -> FakeValkey:
        captured["url"] = received_url
        return client

    monkeypatch.setattr(section03_activation, "_valkey_client", valkey_client)

    adapter = create_adapter(online_factory=online_factory)

    assert isinstance(adapter, FeastPostgresAdapter)
    assert adapter._dsn == dsn
    assert captured == {"repo": repo, "url": valkey_url}
    stores = adapter._feast_apply.__self__
    assert isinstance(stores, Section03Stores)
    assert stores._postgres._dsn == dsn
    assert stores._online is online
    assert stores._valkey is client
    assert adapter._valkey_materialize.__self__ is stores
    assert adapter._feast_fingerprint.__self__ is stores
    assert adapter._valkey_fingerprint.__self__ is stores


def test_create_adapter_uses_explicit_environ_and_valkey_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("EDAI2_POSTGRES_DSN", "EDAI2_FEAST_REPO", "EDAI2_VALKEY_URL"):
        monkeypatch.delenv(name, raising=False)
    dsn = "postgresql://explicit@db:5432/edai2"
    repo = "/explicit/feast-repo"
    valkey_url = "explicit-valkey:6380"
    environ = {
        "EDAI2_POSTGRES_DSN": dsn,
        "EDAI2_FEAST_REPO": repo,
        "EDAI2_VALKEY_URL": valkey_url,
    }
    online = FakeOnline()
    client = FakeValkey()
    captured: list[tuple[str, str]] = []

    def online_factory(received_repo: str) -> FakeOnline:
        captured.append(("repo", received_repo))
        return online

    def valkey_factory(received_url: str) -> FakeValkey:
        captured.append(("url", received_url))
        return client

    monkeypatch.setattr(
        section03_activation,
        "_valkey_client",
        lambda _url: pytest.fail("default Valkey client must not be used"),
    )

    adapter = create_adapter(
        environ, online_factory=online_factory, valkey_factory=valkey_factory
    )

    assert captured == [("repo", repo), ("url", valkey_url)]
    assert adapter._dsn == dsn
    stores = adapter._feast_apply.__self__
    assert stores._postgres._dsn == dsn
    assert stores._online is online
    assert stores._valkey is client


def _install_fake_redis(monkeypatch: pytest.MonkeyPatch, sentinel: object) -> dict[str, Any]:
    captured: dict[str, Any] = {}
    module = ModuleType("redis")

    def Redis(**kwargs: Any) -> object:
        captured.update(kwargs)
        return sentinel

    module.Redis = Redis  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "redis", module)
    return captured


def test_valkey_client_parses_host_and_port(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinel = object()
    captured = _install_fake_redis(monkeypatch, sentinel)

    assert _valkey_client("host:6379") is sentinel
    assert captured == {
        "host": "host",
        "port": 6379,
        "password": None,
        "ssl": False,
        "decode_responses": True,
    }


def test_valkey_client_parses_password_and_ssl(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinel = object()
    captured = _install_fake_redis(monkeypatch, sentinel)

    assert _valkey_client("host:6379,password=x,ssl=true") is sentinel
    assert captured == {
        "host": "host",
        "port": 6379,
        "password": "x",
        "ssl": True,
        "decode_responses": True,
    }
