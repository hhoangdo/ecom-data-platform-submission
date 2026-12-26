"""Send two requests, then find each one by its request ID on the logs and traces pages. Usage: OUT_DIR PASSWORD_FILE."""
import contextlib, io, json, subprocess, sys, time, uuid
from pathlib import Path

from opentelemetry import trace
from playwright.sync_api import sync_playwright

from vina_bim_shop.llm.observability import REQUEST_ID_ATTRIBUTE, configure_tracing, log_request

out, password = Path(sys.argv[1]), Path(sys.argv[2]).read_text().strip()
KUBECTL = ["kubectl", "--kubeconfig", "tmp/l06/kubeconfig", "--context", "kind-edai2-l06", "-n", "l06-telemetry"]
configure_tracing("fixture-coordinator", {"EDAI2_OTEL_ENDPOINT": "http://127.0.0.1:14318/v1/traces"})
ids, lines = [str(uuid.uuid4()), str(uuid.uuid4())], io.StringIO()
traces = []
for request_id in ids:
    with trace.get_tracer("l06").start_as_current_span("fixture-request") as span, contextlib.redirect_stdout(lines):
        span.set_attribute(REQUEST_ID_ATTRIBUTE, request_id)
        log_request("chat", request_id=request_id, status=200)
        time.sleep(0.05)
    traces.append(f"{span.get_span_context().trace_id:032x}")
trace.get_tracer_provider().force_flush()
subprocess.run([*KUBECTL, "exec", "-i", "fixture-coordinator", "--", "sh", "-c", "cat > /proc/1/fd/1"], input=lines.getvalue(), text=True, check=True)
time.sleep(20)
result = {"request_ids": ids, "trace_ids": traces}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1600, "height": 900})
    page.goto("http://127.0.0.1:13000/d/edai2-logs"); page.wait_for_url("**/login**")
    page.fill("input[name=user]", "admin"); page.fill("input[name=password]", password); page.click("button[type=submit]")
    page.wait_for_url(lambda url: "/login" not in url); page.wait_for_timeout(5000)
    result["address_after_login"] = page.url.split("?")[0]
    for name, needles in (("logs", ids), ("traces", traces)):
        for label, value in (("no filter", ""), ("first request", ids[0])):
            answers = []
            handler = lambda r: answers.append(r.text()) if "/api/ds/query" in r.url or "/api/datasources" in r.url else None
            page.on("response", handler)
            page.goto(f"http://127.0.0.1:13000/d/edai2-{name}?var-request_id={value}"); page.wait_for_timeout(7000)
            text = page.locator("body").inner_text()
            result[f"{name}, {label}"] = {"first shown": needles[0] in text, "second shown": needles[1] in text, "error": any('"error":"' in a for a in answers)}
            page.remove_listener("response", handler)
        page.screenshot(path=out / f"grafana-{name}.png")
    browser.close()
(out / "result-lookup.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result, indent=1))
