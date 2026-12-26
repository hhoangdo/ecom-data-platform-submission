"""Ask the four fixed questions one at a time, and save each request and reply."""
import json, pathlib, sys, time, urllib.request, uuid
out = pathlib.Path(sys.argv[1]); suffix = sys.argv[2] if len(sys.argv) > 2 else ""
names = sys.argv[3:]
Q = {
    "clarification": "Did order frequency change recently?",
    "knowledge": "What counts as customer order frequency, and which runbook should I use?",
    "drift": "Did order frequency change between April 11 and April 30, 2026, and what context can you show for CUS-BDG-00000004?",
    "combined": "Explain what counts, then check April 11–30, 2026.",
}
for name in names or Q:
    body = {"session_id": str(uuid.uuid4()), "message": Q[name]}
    request = urllib.request.Request("http://127.0.0.1:8094/v1/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=330) as reply:
        status, answer = reply.status, json.load(reply)
    seconds = round(time.perf_counter() - started, 1)
    (out / f"chat-{name}{suffix}.json").write_text(json.dumps({"request": body, "status": status, "seconds": seconds, "response": answer}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(name, status, seconds, "s |", answer["route"], answer["safety_action"], answer.get("reason"), "| claims", len(answer["claims"]), "| tools", [(c["tool"], c["status"]) for c in answer["tool_calls"]], flush=True)
