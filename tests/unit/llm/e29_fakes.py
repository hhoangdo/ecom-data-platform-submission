"""Offline fakes shared by the E29 tests. They are test doubles, not live evidence."""

from __future__ import annotations

import importlib
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[3]


def import_real(name: str) -> ModuleType:
    """Import a repository module under its real dotted name, so Mutmut links the test to it."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    return importlib.import_module(name)


def fresh_import(monkeypatch, name: str) -> ModuleType:
    """Import a new copy of a module and restore the previous module after the test."""
    monkeypatch.setitem(sys.modules, name, ModuleType(name))
    del sys.modules[name]
    return import_real(name)


def flat(sql: str) -> str:
    """Collapse whitespace so SQL can be compared without depending on its layout."""
    return " ".join(sql.split())


class RecordingConnection:
    """Record statements in order and return one scripted row list for each fetch."""

    def __init__(self, *replies: list[dict[str, Any]]) -> None:
        self.replies = list(replies)
        self.statements: list[tuple[str, Any]] = []
        self.events: list[str] = []

    @asynccontextmanager
    async def transaction(self):
        self.events.append("begin")
        try:
            yield
        except BaseException:
            self.events.append("rollback")
            raise
        self.events.append("commit")

    @asynccontextmanager
    async def cursor(self):
        yield self

    async def execute(self, sql: str, parameters: Any = None) -> RecordingConnection:
        if parameters is not None:
            assert sql.count("%s") == len(parameters), "placeholder count differs from parameters"
        self.statements.append((flat(sql), parameters))
        return self

    async def executemany(self, sql: str, rows: list[tuple]) -> None:
        assert all(sql.count("%s") == len(row) for row in rows), "placeholder count differs from parameters"
        self.statements.append((flat(sql), rows))

    async def fetchall(self) -> list[dict[str, Any]]:
        assert self.replies, f"no scripted rows for: {self.statements[-1][0]}"
        return self.replies.pop(0)

    async def close(self) -> None:
        self.events.append("close")


def operations_store(connection: RecordingConnection, **options):
    from vina_bim_shop.llm.adapters.operations_rag import OperationsStore

    store = OperationsStore("postgresql://offline", "feast-repo", **options)
    store._connection_factory = lambda: connection
    return store


def install_feast(monkeypatch, *, chunks: dict | None = None, customers: dict | None = None) -> SimpleNamespace:
    """Replace FeastOnline in operations_rag. Returned calls are (method, repo, *arguments)."""
    from vina_bim_shop.llm.adapters import operations_rag

    log = SimpleNamespace(calls=[], chunks=chunks or {}, customers=customers or {})

    class FakeFeastOnline:
        def __init__(self, repo) -> None:
            self.repo = repo

        def chunks(self, index_version, chunk_ids):
            log.calls.append(("chunks", self.repo, index_version, list(chunk_ids)))
            return {key: log.chunks[key] for key in chunk_ids if key in log.chunks}

        def customer(self, customer_id, manifest_sha256):
            log.calls.append(("customer", self.repo, customer_id, manifest_sha256))
            return log.customers.get(customer_id)

        def publish(self, chunk_rows, customer_rows):
            log.calls.append(("publish", self.repo, chunk_rows, customer_rows))

    monkeypatch.setattr(operations_rag, "FeastOnline", FakeFeastOnline)
    return log


class _Aspect(type):
    """Give DataHub enum classes their member names as values."""

    def __getattr__(cls, name: str) -> str:
        if name.startswith("__") or name.upper() != name:
            raise AttributeError(name)
        return name


def _plain(value: Any) -> Any:
    if isinstance(type(value), _Aspect):
        return {"_class": type(value).__name__, **{key: _plain(item) for key, item in vars(value).items()}}
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


class DataHub:
    """Hold emitted proposals and serve them back through the graph and GraphQL reads."""

    def __init__(self) -> None:
        self.servers: list[str] = []
        self.proposals: list[Any] = []
        self.aspects: dict[tuple[str, str], Any] = {}
        self.posts: list[dict[str, Any]] = []

    def emitted(self, urn: str | None = None) -> list[tuple[str, dict]]:
        """Return (urn, plain aspect) pairs in the order they were emitted."""
        return [(p.entityUrn, _plain(p.aspect)) for p in self.proposals if urn in (None, p.entityUrn)]

    def post(self, url: str, *, json: dict, timeout: float) -> SimpleNamespace:
        self.posts.append({"url": url, "json": json, "timeout": timeout})
        urn = json["variables"]["urn"]
        events = [
            {"runId": a["runId"], "asserteeUrn": a["asserteeUrn"], "result": {"type": a["result"]["type"]}}
            for _, a in self.emitted(urn) if a["_class"] == "AssertionRunEventClass"
        ]
        body = {"data": {"assertion": {"urn": urn, "runEvents": {"runEvents": events}}}}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)


def install_datahub(monkeypatch) -> tuple[DataHub, ModuleType, ModuleType]:
    """Stub the absent datahub package. Return the hub and fresh emitter and rag modules."""
    hub = DataHub()

    def init(self, **fields) -> None:
        vars(self).update(fields)

    classes: dict[str, type] = {}

    def schema_class(name: str) -> type:
        if name.startswith("__"):
            raise AttributeError(name)
        return classes.setdefault(name, _Aspect(name, (), {
            "__init__": init, "to_obj": _plain, "__eq__": lambda self, other: _plain(self) == _plain(other),
        }))

    class RestEmitter:
        def __init__(self, gms_url: str) -> None:
            hub.servers.append(gms_url)

        def emit(self, proposal) -> None:
            hub.proposals.append(proposal)
            hub.aspects[proposal.entityUrn, type(proposal.aspect).__name__] = proposal.aspect

    class Graph:
        def __init__(self, *, config) -> None:
            hub.servers.append(config.server)

        def get_aspect(self, *, entity_urn: str, aspect_type: type):
            return hub.aspects.get((entity_urn, aspect_type.__name__))

    contents: dict[str, dict[str, Any]] = {
        "datahub": {}, "datahub.emitter": {}, "datahub.metadata": {}, "datahub.ingestion": {}, "datahub.ingestion.graph": {},
        "datahub.emitter.mcp": {"MetadataChangeProposalWrapper": SimpleNamespace},
        "datahub.emitter.rest_emitter": {"DataHubRestEmitter": RestEmitter},
        "datahub.metadata.schema_classes": {"__getattr__": schema_class},
        "datahub.ingestion.graph.client": {"DatahubClientConfig": SimpleNamespace, "DataHubGraph": Graph},
    }
    for name, members in contents.items():
        module = ModuleType(name)
        module.__path__ = []  # type: ignore[attr-defined]
        vars(module).update(members)
        monkeypatch.setitem(sys.modules, name, module)
    import requests

    monkeypatch.setattr(requests, "post", hub.post)
    emitter = fresh_import(monkeypatch, "vina_bim_shop.datahub_lineage.emitter")
    rag = fresh_import(monkeypatch, "vina_bim_shop.datahub_lineage.rag")
    return hub, emitter, rag
