"""Build the Section 03 activation adapter from the configured Feast and Valkey stores.

Each store holds a marker naming the bundle it last served. A marker is written only
after the real registry entry or online rows read back with the selected manifest hash.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Mapping
from typing import Any, Callable

from .feast_online import CUSTOMER_AMOUNTS, CUSTOMER_COUNTS, CUSTOMER_SERVICE, CUSTOMER_VIEW, FeastOnline, feature_objects
from .feast_postgres import FeastPostgresAdapter, Section03AdapterError, _fetch_all

MARKER_SERVICE = "section03_active_bundle"
MARKER_TAG = "manifest_sha256"
MARKER_KEY = "edai2:section03:active_manifest_sha256"
READBACK_BATCH = 1000
_FIELDS = ("id", "event_timestamp", "created", *CUSTOMER_COUNTS, *CUSTOMER_AMOUNTS)


class Section03Stores:
    """Publish one staged bundle to Feast and Valkey and report what each store serves."""

    def __init__(self, postgres: FeastPostgresAdapter, online: FeastOnline, valkey: Any) -> None:
        self._postgres = postgres
        self._online = online
        self._valkey = valkey

    async def apply_feast(self, manifest_sha256: str | None) -> None:
        """Register the customer view and mark this bundle as active. None removes only the marker."""

        await asyncio.to_thread(self._apply_feast, manifest_sha256)

    def _apply_feast(self, manifest_sha256: str | None) -> None:
        from feast import FeatureService

        store = self._online.store
        if manifest_sha256 is None:
            if self._feast_marker() is not None:
                store.delete_feature_service(MARKER_SERVICE)
            return
        _, customer, _, customer_view, _, customer_service = feature_objects()
        store.apply([customer, customer_view, customer_service])
        store.get_feature_service(CUSTOMER_SERVICE)
        store.apply([FeatureService(name=MARKER_SERVICE, features=[customer_view], tags={MARKER_TAG: manifest_sha256})])

    def _feast_marker(self) -> str | None:
        from feast.errors import FeatureServiceNotFoundException

        try:
            return self._online.store.get_feature_service(MARKER_SERVICE).tags.get(MARKER_TAG)
        except FeatureServiceNotFoundException:
            return None

    async def materialize_valkey(self, manifest_sha256: str | None) -> None:
        """Write and read back the staged rows before naming the bundle as served."""

        await asyncio.to_thread(self._valkey.delete, MARKER_KEY)
        if manifest_sha256 is None:
            return
        async with self._postgres._connection() as connection:
            staged = await _fetch_all(
                connection,
                f"SELECT {', '.join(_FIELDS)} FROM edai2_section03_training_row WHERE manifest_sha256 = %s ORDER BY id",
                (manifest_sha256,),
            )
        if not staged:
            raise Section03AdapterError("Section 03 has no staged customer rows")
        rows = [{**row, "manifest_sha256": manifest_sha256, "observed_at": row["event_timestamp"]} for row in staged]
        await asyncio.to_thread(self._publish_rows, rows, manifest_sha256)

    def _publish_rows(self, rows: list[dict[str, Any]], manifest_sha256: str) -> None:
        import pandas as pd

        self._online.store.write_to_online_store(CUSTOMER_VIEW, pd.DataFrame.from_records(rows), transform_on_write=False)
        for start in range(0, len(rows), READBACK_BATCH):
            batch = rows[start:start + READBACK_BATCH]
            served = {row["id"]: row for row in self._online.customers([row["id"] for row in batch])}
            for row in batch:
                found = served.get(row["id"])
                if found is None or any(found[name] != row[name] for name in (MARKER_TAG, *CUSTOMER_COUNTS, *CUSTOMER_AMOUNTS)):
                    raise Section03AdapterError("Valkey customer rows differ from the staged Section 03 bundle")
        self._valkey.set(MARKER_KEY, manifest_sha256)

    async def feast_fingerprint(self) -> str:
        """Return `feast:` and the marked manifest hash, or `feast:None` when no bundle is marked."""

        return f"feast:{await asyncio.to_thread(self._feast_marker)}"

    async def valkey_fingerprint(self) -> str:
        """Return `valkey:` and the marked manifest hash, or `valkey:None` when no bundle is marked."""

        return f"valkey:{await asyncio.to_thread(self._valkey.get, MARKER_KEY)}"


def create_adapter(
    environ: Mapping[str, str] | None = None,
    *,
    online_factory: Callable[[str], FeastOnline] = FeastOnline,
    valkey_factory: Callable[[str], Any] | None = None,
) -> FeastPostgresAdapter:
    """Return the activation adapter named by ``EDAI2_SECTION03_ADAPTER_FACTORY``."""

    settings = os.environ if environ is None else environ
    dsn = settings["EDAI2_POSTGRES_DSN"]
    stores = Section03Stores(
        FeastPostgresAdapter(dsn=dsn),
        online_factory(settings["EDAI2_FEAST_REPO"]),
        (valkey_factory or _valkey_client)(settings["EDAI2_VALKEY_URL"]),
    )
    return FeastPostgresAdapter(
        dsn=dsn, feast_apply=stores.apply_feast, valkey_materialize=stores.materialize_valkey,
        feast_fingerprint=stores.feast_fingerprint, valkey_fingerprint=stores.valkey_fingerprint,
    )


def _valkey_client(connection_string: str) -> Any:
    """Open the store Feast uses, from Feast's ``host:port[,option=value]`` form."""

    import redis

    address, *options = connection_string.split(",")
    host, _, port = address.rpartition(":")
    settings = dict(option.split("=", 1) for option in options)
    return redis.Redis(
        host=host, port=int(port), password=settings.get("password"),
        ssl=settings.get("ssl", "false").lower() == "true", decode_responses=True,
    )


__all__ = ["MARKER_KEY", "MARKER_SERVICE", "Section03Stores", "create_adapter"]
