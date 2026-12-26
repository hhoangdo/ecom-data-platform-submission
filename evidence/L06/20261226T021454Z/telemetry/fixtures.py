"""Print fixture pods for the telemetry check. Every number they serve is invented."""
import json
import sys

SH = r'''
mkdir -p /tmp/www; n=0
( while true; do n=$((n+1)); awk -v n=$n -f /fixture/metrics.awk > /tmp/www/next; mv /tmp/www/next /tmp/www/metrics.txt; sleep 5; done ) &
( while true; do echo "{\"event\": \"fixture\", \"trace_id\": null, \"service\": \"$NAME\"}"; sleep 30; done ) &
exec httpd -f -p 8080 -h /tmp/www
'''

def counter(name, labels, per):
    """per is the growth every five seconds. A negative value means a small moving gauge."""
    return name, labels, per

def awk(rows):
    out = ["BEGIN {"]
    for name, labels, per in rows:
        out.append('  printf "%s %.3f\\n", ' + json.dumps(f"{name}{{{labels}}}") + f", {'n*' + str(per) if per >= 0 else '2+n%3'}")
    return "\n".join([*out, "}"])

def hist(name, labels, buckets, per, avg):
    rows = [counter(name + "_bucket", f'{labels},le="{le}"', per * share) for le, share in buckets]
    return rows + [counter(name + "_count", labels, per), counter(name + "_sum", labels, per * avg)]

def api(short, service, route):
    base = f'service="{service}",route="{route}"'
    return [counter(f"edai2_{short}_requests_total", f'{base},status="200"', .5), counter(f"edai2_{short}_requests_total", f'{base},status="422"', .05),
            *hist(f"edai2_{short}_request_duration_seconds", f'{base},status="200"', (("0.1", .4), ("0.5", .9), ("0.75", .97), ("+Inf", 1)), .5, .2)]

chat = api("chat", "edai2-coordinator", "/v1/chat")
for agent in ("coordinator", "support", "drift"):
    chat.append(counter("edai2_agent_active_requests", f'agent="{agent}"', -1))
    for config, per in (("v1-primary", .3), ("v2-primary", .2), ("v1-comparison", .1)):
        chat += [counter("edai2_agent_calls_total", f'agent="{agent}",agent_config="{config}"', per), counter("edai2_agent_failures_total", f'agent="{agent}",agent_config="{config}"', per / 10)]
for tool in ("search_ecommerce_knowledge", "detect_customer_order_drift"):
    chat += [counter("edai2_api_tool_calls_total", f'tool="{tool}"', .4), counter("edai2_api_tool_failures_total", f'tool="{tool}",error_code="dependency_timeout"', .04)]
chat += [counter("edai2_safety_actions_total", f'safety_action="{a}"', p) for a, p in (("allow", .4), ("redact", .05), ("reject", .03), ("abstain", .02))]
for kind, avg in (("input", 6200), ("output", 500)):
    chat += [counter("edai2_chat_request_tokens_count", f'kind="{kind}"', .5), counter("edai2_chat_request_tokens_sum", f'kind="{kind}"', .5 * avg)]

def mcp(tool): return [counter("edai2_mcp_calls_total", f'tool="{tool}",status="{s}"', p) for s, p in (("succeeded", .4), ("failed", .04))]

model = []
for name, per in (("fixture-main", 1), ("fixture-comparison", .5)):
    label = f'engine="0",model_name="{name}"'
    model += [counter("vllm:prompt_tokens_total", label, 3000 * per), counter("vllm:generation_tokens_total", label, 250 * per),
              counter("vllm:prefix_cache_queries_total", label, 3000 * per), counter("vllm:prefix_cache_hits_total", label, 1800 * per),
              *hist("vllm:e2e_request_latency_seconds", label, (("10", .2), ("20", .6), ("40", .95), ("+Inf", 1)), per, 18),
              *hist("vllm:time_to_first_token_seconds", label, (("1", .5), ("2.5", .9), ("5", .98), ("+Inf", 1)), per, 1.3)]

PODS = {
    "coordinator": chat,
    "retrieval-agent": api("retrieval", "edai2-retrieval-agent", "/v1/retrieval/search") + mcp("search_ecommerce_knowledge"),
    "drift-agent": api("drift", "edai2-drift-agent", "/v1/drift") + mcp("detect_customer_order_drift"),
    "feast-offline-writer": [counter("edai2_feature_updates_offline_lag", 'partition="0"', -1)],
    "feast-online-writer": [counter("edai2_feature_updates_online_lag", 'partition="0"', -1)],
    "llmd-primary": model,
    "unrelated-pod": [],
}
items = []
for name, rows in PODS.items():
    label = "app" if name.startswith("llmd") else "app.kubernetes.io/name"
    meta = {"namespace": sys.argv[1], "labels": {label: name, "l06.fixture": "true"}}
    items += [
        {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {**meta, "name": f"fixture-{name}"}, "data": {"run.sh": SH, "metrics.awk": awk(rows)}},
        {"apiVersion": "v1", "kind": "Pod", "metadata": {**meta, "name": f"fixture-{name}", "annotations": {"prometheus.io/scrape": "true", "prometheus.io/port": "8080", "prometheus.io/path": "/metrics.txt"}},
         "spec": {"terminationGracePeriodSeconds": 1, "volumes": [{"name": "fixture", "configMap": {"name": f"fixture-{name}"}}],
                  "containers": [{"name": "fixture", "image": "busybox:1.36", "command": ["sh", "/fixture/run.sh"], "env": [{"name": "NAME", "value": name}],
                                  "volumeMounts": [{"name": "fixture", "mountPath": "/fixture"}],
                                  "resources": {"requests": {"cpu": "5m", "memory": "8Mi"}, "limits": {"cpu": "50m", "memory": "32Mi"}}}]}},
    ]
print(json.dumps({"apiVersion": "v1", "kind": "List", "items": items}))
