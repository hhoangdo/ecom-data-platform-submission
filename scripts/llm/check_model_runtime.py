"""Check that one model server picks the right tool for six fixed questions, and time it."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import yaml

from vina_bim_shop.llm.mcp.drift import DRIFT_TOOL_NAME, mcp as drift_mcp
from vina_bim_shop.llm.mcp.retrieval import RETRIEVAL_TOOL_NAME, mcp as retrieval_mcp

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "infra/helm/edai2/service-agent"
VALUES = ROOT / "infra/helm/edai2/values"
MAX_TURNS = 4
CACHE_METRICS = ("vllm:prefix_cache_queries_total", "vllm:prefix_cache_hits_total")
# kagent names a specialist tool after its namespace and agent name.
SPECIALISTS = {"support": "edai2__NS__support", "drift": "edai2__NS__drift"}
BASELINE = {"start": "2026-04-04T00:00:00+00:00", "end": "2026-04-11T00:00:00+00:00"}


def _drift_arguments(first: str, end: str) -> dict:
    return {
        "id": None, "baseline_window": BASELINE,
        "candidate_window": {"start": f"{first}T00:00:00+00:00", "end": f"{end}T00:00:00+00:00"},
        "feature_name": "f_customer_order_frequency_7d",
    }


APRIL = _drift_arguments("2026-04-11", "2026-05-01")
MID_APRIL = _drift_arguments("2026-04-15", "2026-04-26")
# Drift and combined prompts carry the same drift_arguments the chat service sends.
CASES = (
    ("knowledge-1", "support", "What counts as customer order frequency?", None),
    ("knowledge-2", "support", "What should an analyst check when a feature health alert fires?", None),
    ("drift-1", "drift", json.dumps(APRIL), APRIL),
    ("drift-2", "drift", json.dumps(MID_APRIL), MID_APRIL),
    ("combined-1", "coordinator-v1-primary", json.dumps({
        "route": "combined", "drift_arguments": APRIL,
        "question": "What does customer order frequency mean, and did it drift from 2026-04-11 to 2026-04-30?",
    }), APRIL),
    ("combined-2", "coordinator-v1-primary", json.dumps({
        "route": "combined", "drift_arguments": MID_APRIL,
        "question": "Explain customer order frequency and compare it from 2026-04-15 to 2026-04-25.",
    }), MID_APRIL),
)

# The agent instructions were adjusted against CASES, so these stay untouched as an unbiased check.
LATE_APRIL = _drift_arguments("2026-04-20", "2026-05-01") | {"id": "CUS-000123"}
HELD_OUT = (
    ("held-knowledge-1", "support", "Which columns must the orders table contain?", None),
    ("held-knowledge-2", "support", "Who owns the fix when the feature health check fails?", None),
    ("held-drift-1", "drift", json.dumps(LATE_APRIL), LATE_APRIL),
    ("held-combined-1", "coordinator-v1-primary", json.dumps({
        "route": "combined", "drift_arguments": LATE_APRIL,
        "question": "When is a metric considered unhealthy, and did customer CUS-000123's group change from 2026-04-20 to 2026-04-30?",
    }), LATE_APRIL),
    ("held-support-route", "coordinator-v1-primary", json.dumps({
        "route": "support", "question": "What does the 7-day window include?"}), None),
)


def agent_texts() -> dict[str, tuple[str, str]]:
    """Read each agent's instructions and description from the chart, so this tests the text that gets deployed."""

    messages = {}
    for name in ("retrieval", "drift", "coordinator"):
        rendered = subprocess.run(
            ["helm", "template", name, str(CHART), "-f", str(VALUES / f"{name}-agent.yaml"),
             "--set", "substrate.bucketName=local", "--show-only", "templates/sandboxagent.yaml"],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout
        for agent in filter(None, yaml.safe_load_all(rendered)):
            spec = agent["spec"]
            messages[agent["metadata"]["name"]] = (spec["declarative"]["systemMessage"], spec.get("description", ""))
    return messages


def tools_for(agent: str, texts: dict[str, tuple[str, str]]) -> list[dict]:
    """Offer each agent the same tools it has in the cluster."""

    if agent.startswith("coordinator"):
        schema = {"type": "object", "properties": {"request": {"type": "string"}}, "required": ["request"]}
        return [_tool(tool, texts[name][1], schema) for name, tool in SPECIALISTS.items()]
    server, name = (retrieval_mcp, RETRIEVAL_TOOL_NAME) if agent == "support" else (drift_mcp, DRIFT_TOOL_NAME)
    tool = server._tool_manager.get_tool(name)
    return [_tool(name, tool.description, tool.parameters)]


def _tool(name: str, description: str, parameters: dict) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


def check_calls(agent: str, calls: list[dict], expected_drift: dict | None) -> str | None:
    """Return why the calls are wrong, or None when they are right."""

    names = [call["name"] for call in calls]
    if any(not isinstance(call["arguments"], dict) for call in calls):
        return "arguments are not a JSON object"
    if agent.startswith("coordinator"):
        wanted = SPECIALISTS.values() if expected_drift else [SPECIALISTS["support"]]
        if sorted(names) != sorted(wanted):
            return f"expected each specialist once, got {names}"
        if not expected_drift:
            return None
        request = next(call for call in calls if call["name"] == SPECIALISTS["drift"])["arguments"].get("request")
        # The specialist receives only this text, so both date ranges must survive the hand-over.
        dates = [window[edge][:10] for window in (expected_drift["baseline_window"], expected_drift["candidate_window"])
                 for edge in ("start", "end")]
        missing = [date for date in dates if date not in str(request)]
        return f"drift request lost dates {missing}" if missing else None
    if len(calls) != 1 or names[0] != (RETRIEVAL_TOOL_NAME if agent == "support" else DRIFT_TOOL_NAME):
        return f"expected one specialist tool call, got {names}"
    arguments = calls[0]["arguments"]
    if agent == "support":
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return "query is empty"
        # A guessed category or date hides the right document.
        filters = [key for key in ("category", "effective_at") if arguments.get(key) is not None]
        return f"invented filters {filters}" if filters else None
    wrong = [key for key in ("baseline_window", "candidate_window") if arguments.get(key) != expected_drift[key]]
    if arguments.get("id") != expected_drift["id"]:
        wrong.append("id")
    return f"changed {wrong}" if wrong else None


def ask(client: httpx.Client, model: str, messages: list[dict], tools: list[dict], max_tokens: int) -> dict:
    """Stream one reply and collect its text, tool calls, tokens and times."""

    payload = {"model": model, "messages": messages, "tools": tools, "tool_choice": "auto", "temperature": 0,
               "top_p": 1, "seed": 20260715, "max_tokens": max_tokens, "stream": True,
               "stream_options": {"include_usage": True}}
    started, first, text, calls, usage = time.perf_counter(), None, "", {}, {}
    with client.stream("POST", "/v1/chat/completions", json=payload) as response:
        if response.is_error:
            raise RuntimeError(f"model returned {response.status_code}: {response.read().decode()[:500]}")
        for line in response.iter_lines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            chunk = json.loads(line[6:])
            if "error" in chunk:
                raise RuntimeError(f"model stream failed: {chunk['error']}")
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices", []):
                delta = choice["delta"]
                if first is None and (delta.get("content") or delta.get("tool_calls")):
                    first = time.perf_counter()
                text += delta.get("content") or ""
                for part in delta.get("tool_calls") or []:
                    call = calls.setdefault(part["index"], {"id": "", "name": "", "arguments": ""})
                    call["id"] = part.get("id") or call["id"]
                    call["name"] += part["function"].get("name") or ""
                    call["arguments"] += part["function"].get("arguments") or ""
    return {
        "text": text, "calls": [calls[index] for index in sorted(calls)],
        "seconds": round(time.perf_counter() - started, 3),
        "first_token_seconds": round(first - started, 3) if first else None,
        "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
    }


def run_case(client: httpx.Client, model: str, case: tuple, texts: dict[str, tuple[str, str]], max_tokens: int) -> dict:
    """Follow one agent's turns until it stops calling tools."""

    case_id, agent, prompt, expected_drift = case
    tools = tools_for(agent, texts)
    messages = [{"role": "system", "content": texts[agent][0]}, {"role": "user", "content": prompt}]
    turns, calls = [], []
    for _ in range(MAX_TURNS):
        turn = ask(client, model, messages, tools, max_tokens)
        turns.append(turn)
        if not turn["calls"]:
            break
        messages.append({"role": "assistant", "content": turn["text"] or None, "tool_calls": [
            {"id": call["id"], "type": "function", "function": {"name": call["name"], "arguments": call["arguments"]}}
            for call in turn["calls"]
        ]})
        for call in turn["calls"]:
            calls.append({"name": call["name"], "arguments": _parse(call["arguments"])})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": "The tool returned a result."})
    problem = check_calls(agent, calls, expected_drift)
    if problem is None and turns[-1]["calls"]:
        problem = "never stopped calling tools"
    return {"id": case_id, "agent": agent, "passed": problem is None, "problem": problem, "calls": calls,
            "seconds": round(sum(turn["seconds"] for turn in turns), 3), "turns": turns}


def _parse(arguments: str) -> object:
    try:
        return json.loads(arguments)
    except json.JSONDecodeError:
        return arguments


def cache_counters(client: httpx.Client) -> dict[str, float | None]:
    """Read the prefix-cache counters. None means the server did not report one."""

    counters: dict[str, float | None] = dict.fromkeys(CACHE_METRICS)
    for line in client.get("/metrics").raise_for_status().text.splitlines():
        name = line.split("{")[0].split(" ")[0]
        if name in counters:
            counters[name] = (counters[name] or 0.0) + float(line.rsplit(" ", 1)[1])
    return counters


def peak_memory_bytes(container: str) -> int | None:
    """Read the container's highest memory use since it started."""

    result = subprocess.run(
        ["docker", "exec", container, "cat", "/sys/fs/cgroup/memory.peak"], capture_output=True, text=True,
    )
    return int(result.stdout) if result.returncode == 0 else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--container", default="edai2-l06-model")
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--held-out", action="store_true", help="use the prompts that never guided the wording")
    args = parser.parse_args()

    texts = agent_texts()
    with httpx.Client(base_url=args.base_url, timeout=args.timeout) as client:
        model = client.get("/v1/models").raise_for_status().json()["data"][0]["id"]
        before, cases = cache_counters(client), []
        for case in HELD_OUT if args.held_out else CASES:
            try:
                result = run_case(client, model, case, texts, args.max_tokens)
            except (httpx.HTTPError, RuntimeError) as error:
                result = {"id": case[0], "agent": case[1], "passed": False, "problem": f"{type(error).__name__}: {error}"}
            cases.append(result)
            print(f"{result['id']}: {'pass' if result['passed'] else 'FAIL'} "
                  f"{result.get('seconds', '-')}s {result['problem'] or ''}", flush=True)
        after = cache_counters(client)
    passed = sum(case["passed"] for case in cases)
    report = {"model": model, "passed": passed, "total": len(cases), "peak_memory_bytes": peak_memory_bytes(args.container),
              "cache_before": before, "cache_after": after, "cases": cases}
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{passed}/{len(cases)} passed. Report: {args.output}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
