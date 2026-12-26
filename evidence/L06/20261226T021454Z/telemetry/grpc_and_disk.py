"""Send one span over OTLP gRPC (4317), then replace the Prometheus pod and read its old samples again."""
import json, os, struct, subprocess, time, urllib.parse, urllib.request
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

KUBECTL = ["kubectl", "--kubeconfig", "tmp/l06/kubeconfig", "--context", "kind-edai2-l06", "-n", "l06-telemetry"]
trace_id, now = os.urandom(16), time.time_ns()
request = ExportTraceServiceRequest()
span = request.resource_spans.add().scope_spans.add().spans.add()
span.trace_id, span.span_id, span.name = trace_id, os.urandom(8), "fixture-grpc"
span.start_time_unix_nano, span.end_time_unix_nano = now, now + 10**6
body = request.SerializeToString()
# gRPC is HTTP/2 with a five-byte prefix: no compression, then the length. Node has an HTTP/2 client built in.
NODE = """
const h2 = require("http2"), body = require("fs").readFileSync(0), c = h2.connect("http://127.0.0.1:14317");
const r = c.request({":method": "POST", ":path": "/opentelemetry.proto.collector.trace.v1.TraceService/Export", "content-type": "application/grpc", te: "trailers"});
r.on("response", h => console.log("HTTP", h[":status"])); r.on("trailers", h => console.log("grpc-status", h["grpc-status"])); r.on("close", () => c.close()); r.resume(); r.end(body);
"""
answer = subprocess.run(["node", "-e", NODE], input=b"\0" + struct.pack(">I", len(body)) + body, capture_output=True, timeout=30)
print("gRPC answer:", answer.stdout.decode().split("\n")[:2], answer.stderr.decode()[:200])
time.sleep(3)
with urllib.request.urlopen(f"http://127.0.0.1:13200/api/traces/{trace_id.hex()}") as response:
    print("gRPC span read back:", response.status, b"fixture-grpc" in response.read())

query = "min_over_time(timestamp(up{job='prometheus'})[30m:15s])"
def oldest():
    out = subprocess.run([*KUBECTL, "exec", "deploy/prometheus-server", "-c", "prometheus-server", "--", "promtool", "query", "instant", "-o", "json", "http://localhost:9090", query], capture_output=True, text=True)
    rows = json.loads(out.stdout or "[]")
    return rows[0]["value"][1] if rows else None
before = oldest()
subprocess.run([*KUBECTL, "delete", "pod", "-l", "app.kubernetes.io/name=prometheus,app.kubernetes.io/component=server"], check=True, capture_output=True)
subprocess.run([*KUBECTL, "rollout", "status", "deploy/prometheus-server", "--timeout=90s"], check=True, capture_output=True)
print("oldest Prometheus sample before and after a new pod:", before, oldest())
