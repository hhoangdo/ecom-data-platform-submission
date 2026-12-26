"""Check the telemetry stack in kind. Usage: verify.py OUT_DIR PASSWORD_FILE. Port-forwards must be open."""
import base64
import contextlib
import io
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from opentelemetry import trace
from playwright.sync_api import sync_playwright

from vina_bim_shop.llm.observability import configure_tracing, log_request

out, password = Path(sys.argv[1]), Path(sys.argv[2]).read_text().strip()
GRAFANA, PROM, LOKI, TEMPO, OTLP = (f"http://127.0.0.1:{p}" for p in (13000, 19091, 13100, 13200, 14318))
KUBECTL = ["kubectl", "--kubeconfig", "tmp/l06/kubeconfig", "--context", "kind-edai2-l06", "-n", "l06-telemetry"]
result = {}


def get(url, auth=False):
    request = urllib.request.Request(url)
    if auth:
        request.add_header("Authorization", "Basic " + base64.b64encode(f"admin:{password}".encode()).decode())
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, None


result["anonymous"] = {path: get(GRAFANA + path)[0] for path in ("/api/search", "/api/dashboards/uid/edai2-http", "/api/datasources")}
result["dashboards"] = {item["uid"]: item["url"] for item in get(GRAFANA + "/api/search?type=dash-db", True)[1]}
result["data_sources"] = {uid: (get(f"{GRAFANA}/api/datasources/uid/{uid}/health", True)[1] or {}).get("status") for uid in ("prometheus", "loki", "tempo")}

# The span and the log line come from the code that our services use.
configure_tracing("fixture-coordinator", {"EDAI2_OTEL_ENDPOINT": OTLP + "/v1/traces"})
line = io.StringIO()
with trace.get_tracer("l06").start_as_current_span("fixture-request") as span, contextlib.redirect_stdout(line):
    log_request("fixture_request", note="telemetry check")
trace.get_tracer_provider().force_flush()
trace_id = f"{span.get_span_context().trace_id:032x}"
subprocess.run([*KUBECTL, "exec", "-i", "fixture-coordinator", "--", "sh", "-c", "cat > /proc/1/fd/1"], input=line.getvalue(), text=True, check=True)
time.sleep(15)


def loki(query):
    now = time.time_ns()
    args = urllib.parse.urlencode({"query": query, "start": now - 1800 * 10**9, "end": now, "limit": 1000})
    return [(s["stream"], [v[1] for v in s["values"]]) for s in get(f"{LOKI}/loki/api/v1/query_range?{args}")[1]["data"]["result"]]


hit = loki(f'{{namespace="l06-telemetry"}} |= "{trace_id}"')
result["trace"] = {
    "trace_id": trace_id,
    "log_stream": hit[0][0] if hit else None, "log_line": hit[0][1][0].strip() if hit else None,
    "tempo_status": get(f"{TEMPO}/api/traces/{trace_id}")[0],
    "through_grafana": get(f"{GRAFANA}/api/datasources/proxy/uid/tempo/api/traces/{trace_id}", True)[0],
}
result["log_scopes"] = {scope: sorted({s.get("service", "?") for s, _ in loki(f'{{namespace="l06-telemetry", log_scope="{scope}"}}')}) for scope in ("application", "system")}
targets = get(PROM + "/api/v1/targets?state=active")[1]["data"]["activeTargets"]
result["targets"] = sorted({(t["labels"]["job"], t["labels"].get("pod", ""), t["health"]) for t in targets if t["labels"].get("namespace") in (None, "l06-telemetry")})
result["alerts"] = {r["name"]: r["state"] + " / " + r["health"] for g in get(PROM + "/api/v1/rules")[1]["data"]["groups"] for r in g["rules"]}

panels = {}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1600, "height": 1400})
    page.goto(GRAFANA + "/d/edai2-http")
    page.wait_for_url("**/login**")
    page.screenshot(path=out / "anonymous-refused.png")
    page.fill("input[name=user]", "admin"); page.fill("input[name=password]", password); page.click("button[type=submit]")
    page.wait_for_url(lambda url: "/login" not in url)
    page.wait_for_timeout(5000)
    current = {}

    def record(response):
        if "/api/ds/query" not in response.url:
            return
        body = response.json()
        for ref, answer in body.get("results", {}).items():
            title = response.request.headers.get("x-panel-title") or response.request.headers.get("x-panel-id", "?")
            rows = sum(len(f["data"]["values"][0]) if f["data"]["values"] else 0 for f in answer.get("frames", []))
            current[f"panel {title} {ref}"] = {"http": response.status, "error": answer.get("error"), "rows": rows}

    page.on("response", record)
    for name in ("http", "compute", "llm", "agents", "ab"):
        current = {}
        suffix = "&var-namespace=l06-telemetry" if name == "compute" else ""
        page.goto(f"{GRAFANA}/d/edai2-{name}?from=now-15m&to=now&kiosk{suffix}")
        page.wait_for_timeout(8000)
        page.screenshot(path=out / f"grafana-{name}.png")
        panels[name] = dict(sorted(current.items()))
    pane = json.dumps({"a": {"datasource": "loki", "queries": [{"refId": "A", "datasource": {"type": "loki", "uid": "loki"}, "expr": f'{{log_scope="application"}} |= "{trace_id}"'}], "range": {"from": "now-30m", "to": "now"}}})
    page.goto(f"{GRAFANA}/explore?schemaVersion=1&orgId=1&panes=" + urllib.parse.quote(pane))
    page.wait_for_timeout(5000)
    page.get_by_text("fixture_request").last.click()
    page.wait_for_timeout(2000)
    page.screenshot(path=out / "loki-line.png")
    link = page.get_by_role("link", name="tempo").or_(page.get_by_role("button", name="tempo"))
    result["log_line_has_tempo_link"] = link.count() > 0
    if link.count():
        link.first.click()
        page.wait_for_timeout(6000)
        page.screenshot(path=out / "loki-to-tempo.png")
        result["trace_shown_after_click"] = page.get_by_text("fixture-request").count() > 0
    browser.close()
result["panels"] = panels
result["panel_errors"] = [f"{d}: {n}" for d, items in panels.items() for n, r in items.items() if r["error"] or r["http"] != 200]
result["panels_without_data"] = [f"{d}: {n}" for d, items in panels.items() for n, r in items.items() if not r["rows"]]
(out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({k: v for k, v in result.items() if k != "panels"}, indent=1))
