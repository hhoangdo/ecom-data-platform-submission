from __future__ import annotations

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]


def _load_script(relative: str):
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OBSERVABILITY = ROOT / "infra/observability"
VALUES = ROOT / "infra/helm/edai2/values"
SERVICES = ("coordinator", "retrieval-agent", "drift-agent", "feast-offline-writer", "feast-online-writer")
# Metrics that our code does not register. Each one was seen on the pinned model build or in a cluster scrape.
EXTERNAL_METRICS = {
    "vllm:prompt_tokens_total", "vllm:generation_tokens_total",
    "vllm:prefix_cache_hits_total", "vllm:prefix_cache_queries_total",
    "vllm:time_to_first_token_seconds_bucket", "vllm:e2e_request_latency_seconds_bucket",
    "container_cpu_usage_seconds_total", "container_memory_working_set_bytes",
    "container_network_receive_bytes_total", "container_network_transmit_bytes_total",
    "container_fs_usage_bytes", "container_fs_limit_bytes",
    "kube_pod_container_resource_limits",
    "kubelet_volume_stats_used_bytes", "kubelet_volume_stats_capacity_bytes",
}


def _values(name: str) -> dict:
    return yaml.safe_load((VALUES / f"{name}.yaml").read_text(encoding="utf-8"))


def _dashboards() -> dict[str, dict]:
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (OBSERVABILITY / "grafana/dashboards").glob("*.json")}


def _lookup_pages() -> dict[str, dict]:
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (OBSERVABILITY / "grafana/lookup").glob("*.json")}


def _alert_rules() -> list[dict]:
    return [rule for group in _values("prometheus")["serverFiles"]["alerting_rules.yml"]["groups"] for rule in group["rules"]]


def _metric_names(query: str) -> set[str]:
    """Return the metric names in one PromQL query."""

    query = re.sub(r'"[^"]*"|\{[^}]*\}|\[[^]]*\]', " ", query)
    query = re.sub(r"\b(by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", " ", query)
    words = re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*(?!\w|:|\s*\()", query)
    return set(words) - {"by", "without", "and", "or", "unless", "bool", "offset"}


def test_every_query_uses_a_metric_that_has_a_source() -> None:
    """A query for a metric that nobody emits shows an empty panel, or an alert that never fires."""
    from prometheus_client import REGISTRY

    import vina_bim_shop.llm.api.chat
    import vina_bim_shop.llm.api.drift
    import vina_bim_shop.llm.api.retrieval
    import vina_bim_shop.llm.streaming.consumer  # noqa: F401

    ours = {name for name in REGISTRY._names_to_collectors if name.startswith("edai2_")}
    queries = [rule["expr"] for rule in _alert_rules()] + [
        target["expr"]
        for dashboard in _dashboards().values() for panel in dashboard["panels"] for target in panel.get("targets", [])
        if target["datasource"]["type"] == "prometheus"
    ]
    names = set().union(*map(_metric_names, queries))
    assert names <= ours | EXTERNAL_METRICS, names - ours - EXTERNAL_METRICS
    assert EXTERNAL_METRICS <= names, "remove external metrics that no query uses"


def test_metric_names_are_read_from_a_query() -> None:
    query = 'histogram_quantile(0.95, sum by (le, pod) (rate(a:b_bucket{x="c"}[5m]))) / on (pod) max(d) > 0.75'
    assert _metric_names(query) == {"a:b_bucket", "d"}


def test_alerts_load_from_the_prometheus_chart() -> None:
    """The chart has no Prometheus Operator, so a PrometheusRule object would do nothing."""
    rules = {rule["alert"]: rule for rule in _alert_rules()}
    assert {name: rule["expr"].split()[-2:] for name, rule in rules.items()} == {
        "EDAI2ApiToolFailureHigh": [">", "0.05"], "EDAI2RetrievalP95High": [">", "0.75"],
        "EDAI2MemoryHigh": [">", "0.90"], "EDAI2DiskHigh": [">", "0.80"],
    }
    assert all(rule["for"] == "5m" for rule in rules.values())
    assert not (OBSERVABILITY / "prometheus/alerts.yaml").exists()


def test_prometheus_keeps_seven_days_on_a_disk() -> None:
    server = _values("prometheus")["server"]
    assert server["retention"] == "7d" and server["persistentVolume"]["enabled"] is True
    # KEDA and the dashboards use rate(...[1m]), which needs at least two samples in one minute.
    assert server["global"]["scrape_interval"] == "15s"


def test_alloy_discovers_pods_and_gives_every_log_one_scope() -> None:
    alloy = (OBSERVABILITY / "alloy/config.alloy").read_text(encoding="utf-8")
    assert 'discovery.kubernetes "pods"' in alloy and "otelcol" not in alloy
    application = re.compile(re.search(r'regex\s*=\s*"([^"]*llmd[^"]*)"', alloy).group(1))
    # Alloy joins the two source labels with ";". Our charts set the first, the model manifests the second.
    for labels in (*(f"{name};" for name in SERVICES), ";llmd-primary", ";llmd-comparison"):
        assert application.fullmatch(labels), labels
    for labels in (";", "grafana;", "drift-agent-section03-import;", "kagent;kagent"):
        assert not application.fullmatch(labels), labels


def test_grafana_needs_a_login_and_finds_its_data_and_dashboards() -> None:
    grafana = _values("grafana")
    assert grafana["grafana.ini"]["auth.anonymous"]["enabled"] is False
    assert grafana["admin"] == {"existingSecret": "grafana", "userKey": "admin-user", "passwordKey": "admin-password"}
    sources = {source["uid"]: source for source in grafana["datasources"]["datasources.yaml"]["datasources"]}
    assert set(sources) == {"prometheus", "loki", "tempo"}
    link = sources["loki"]["jsonData"]["derivedFields"][0]
    assert link["datasourceUid"] == "tempo"
    line = json.dumps({"event": "chat", "trace_id": "0af7651916cd43dd8448eb211c80319c"})
    assert re.search(link["matcherRegex"], line).group(1) == "0af7651916cd43dd8448eb211c80319c"

    maps = {item["name"]: item["files"] for item in yaml.safe_load((OBSERVABILITY / "kustomization.yaml").read_text(encoding="utf-8"))["configMapGenerator"]}
    assert {Path(name).stem for name in maps[grafana["dashboardsConfigMaps"]["edai2"]]} == set(_dashboards()) | {"logs", "traces"}
    assert _values("alloy")["alloy"]["configMap"] == {"create": False, "name": "edai2-alloy-config", "key": "config.alloy"}
    assert maps["edai2-alloy-config"] == ["alloy/config.alloy"]


def test_stable_labels_alert_fixtures_and_structured_trace_are_exact() -> None:
    """Unknown labels, absent alert transitions, or a second trace root invalidate telemetry evidence."""
    capture = _load_script("scripts/qa/capture_edai2_evidence.py")
    assert capture.STABLE_LABELS == ("service", "route", "agent", "tool", "model_version", "agent_config", "index_version", "status", "safety_action", "log_scope")
    with pytest.raises(ValueError, match="label"):
        capture.validate_labels({"service": "api", "customer_id": "42"})
    assert set(capture.ALERT_FIXTURES) == {"EDAI2ApiToolFailureHigh", "EDAI2RetrievalP95High", "EDAI2MemoryHigh", "EDAI2DiskHigh"}
    assert all(set(states) == {"pending", "firing"} for states in capture.ALERT_FIXTURES.values())
    capture.validate_trace_fixture(capture.TRACE_FIXTURE)
    bad = [dict(span) for span in capture.TRACE_FIXTURE]
    bad[-1]["parent"] = None
    with pytest.raises(ValueError, match="root"):
        capture.validate_trace_fixture(bad)


def test_observability_contract_validates_all_fixture_values_and_scope_separation() -> None:
    """Changing one pending/firing threshold, parent, dashboard, or log scope must fail closed."""
    capture = _load_script("scripts/qa/capture_edai2_evidence.py")
    capture.validate_observability_contract(ROOT)


@pytest.mark.parametrize("file,old,new,match", [
    ("infra/observability/alloy/config.alloy", 'replacement   = "application"', 'replacement   = "system"', "log scopes"),
    ("infra/observability/alloy/config.alloy", 'replacement  = "system"', 'replacement  = "application"', "log scopes"),
    ("infra/observability/alloy/config.alloy", "llmd-.+", ".*", "log scopes"),
    ("infra/observability/kustomization.yaml", "      - grafana/lookup/logs.json\n", "", "dashboard"),
    ("infra/observability/kustomization.yaml", "grafana/dashboards/ab.json", "grafana/dashboards/missing.json", "dashboard"),
    ("infra/helm/edai2/values/prometheus.yaml", "alert: EDAI2DiskHigh", "alert: Other", "alert"),
])
def test_observability_contract_reads_the_settings_and_not_the_comments(tmp_path: Path, file: str, old: str, new: str, match: str) -> None:
    capture = _load_script("scripts/qa/capture_edai2_evidence.py")
    shutil.copytree(OBSERVABILITY, tmp_path / "infra/observability")
    (tmp_path / "infra/helm/edai2/values").mkdir(parents=True)
    shutil.copy(VALUES / "prometheus.yaml", tmp_path / "infra/helm/edai2/values")
    capture.validate_observability_contract(tmp_path)
    path = tmp_path / file
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        capture.validate_observability_contract(tmp_path)


def test_dashboards_keep_log_scopes_separate_and_cover_required_panels() -> None:
    """A merged log selector or omitted rubric metric would hide the required signal."""
    dashboards = _dashboards()
    assert {name: item["uid"] for name, item in dashboards.items()} == {name: f"edai2-{name}" for name in ("http", "compute", "agents", "llm", "ab")}
    titles = {name: {panel["title"] for panel in item["panels"]} for name, item in dashboards.items()}
    assert {"RPS", "Request count", "Failures"} <= titles["http"]
    assert {"CPU", "RAM", "Disk", "Network"} <= titles["compute"]
    assert {"Agent calls", "Tool calls", "MCP calls", "Tool failures", "Agent failures", "Active requests", "Application logs"} <= titles["agents"]
    assert {"Input tokens", "Output tokens", "Total tokens", "Generation RTT", "TTFT", "Prefix-cache hit ratio", "Safety/PII"} <= titles["llm"]
    assert {"Agent arms", "Model arms", "Sample counts", "Model latency"} <= titles["ab"]
    log_queries = [target["expr"] for dashboard in dashboards.values() for panel in dashboard["panels"] for target in panel.get("targets", []) if "log_scope" in target.get("expr", "")]
    assert log_queries and all("log_scope=~" not in query for query in log_queries)


def test_the_logs_and_traces_pages_find_one_request() -> None:
    """The logs and traces web addresses open these two fixed uids."""
    from vina_bim_shop.llm.observability import REQUEST_ID_ATTRIBUTE

    pages = _lookup_pages()
    assert {name: page["uid"] for name, page in pages.items()} == {"logs": "edai2-logs", "traces": "edai2-traces"}
    targets = {}
    for name, page in pages.items():
        assert [(item["name"], item["type"]) for item in page["templating"]["list"]] == [("request_id", "textbox")]
        [panel] = page["panels"]
        [targets[name]] = panel["targets"]
    assert targets["logs"]["datasource"] == {"type": "loki", "uid": "loki"}
    assert targets["logs"]["expr"] == '{log_scope="application"} |= "${request_id}"'
    assert targets["traces"]["datasource"] == {"type": "tempo", "uid": "tempo"} and targets["traces"]["queryType"] == "traceql"
    assert targets["traces"]["query"] == f'{{ span.{REQUEST_ID_ATTRIBUTE} =~ ".*${{request_id}}.*" }}'


def test_every_panel_has_a_place_a_data_source_a_unit_and_a_legend() -> None:
    for name, dashboard in _dashboards().items():
        used: set[tuple[int, int]] = set()
        for panel in dashboard["panels"]:
            where = f"{name}: {panel['title']}"
            grid = panel["gridPos"]
            cells = {(x, y) for x in range(grid["x"], grid["x"] + grid["w"]) for y in range(grid["y"], grid["y"] + grid["h"])}
            assert not cells & used and max(x for x, _ in cells) < 24, where
            used |= cells
            for target in panel.get("targets", []):
                assert target["datasource"]["uid"] == target["datasource"]["type"], where
                if target["datasource"]["type"] == "prometheus":
                    assert target["legendFormat"] and panel["fieldConfig"]["defaults"]["unit"], where


def test_ingress_controller_is_pinned_runs_once_and_answers_429() -> None:
    """test_l06_ingress_and_airflow.py checks the routes, the logins and the limits."""
    controller = yaml.safe_load((VALUES / "ingress-nginx.yaml").read_text(encoding="utf-8"))["controller"]
    catalog = yaml.safe_load((ROOT / "infra/helm/edai2/releases.yaml").read_text(encoding="utf-8"))
    assert catalog["versions"]["ingress_nginx_chart"] == "4.15.1"
    assert controller["replicaCount"] == 1
    assert controller["config"]["limit-req-status-code"] == "429"
