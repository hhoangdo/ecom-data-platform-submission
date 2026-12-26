"""Run the live E05 (prefix cache) and E26 (cold and ready workers) tests. benchmark_inference.py calls this file.

Both tests change the running release, so they always put the old settings back, even after a failure.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Callable
from datetime import datetime, timezone
from statistics import median

import httpx

from vina_bim_shop.llm.evaluation import nearest_rank_p95

if __package__:
    from .operational_evaluation import http_request, judge, load_cases
else:
    from operational_evaluation import http_request, judge, load_cases

COUNTERS = {"vllm:prefix_cache_queries_total": "queries", "vllm:prefix_cache_hits_total": "hits"}
DRIFT_FACTS = ["0.120527", "11,966"]
# A question that never gets a valid reply stops here.
REPLY_LIMIT_SECONDS = 900


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def run_command(command: list[str]) -> str:
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=1800)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command[:3])} failed: {result.stderr.strip()[-500:]}")
    return result.stdout


def _spread(values: list[float]) -> dict | None:
    return {"median": median(values), "p95": nearest_rank_p95(values), "range": [min(values), max(values)]} if values else None


def _change(before: float | None, after: float | None) -> float | None:
    return round((after / before - 1) * 100, 1) if before and after is not None else None


class Model:
    """One vLLM server. It needs VLLM_SERVER_DEV_MODE=1 for the cache reset."""

    def __init__(self, settings: dict) -> None:
        headers = {"Authorization": f"Bearer {os.environ[settings['bearer_env']]}"} if settings.get("bearer_env") else {}
        self.settings = settings
        self.client = httpx.Client(base_url=settings["base_url"], headers=headers, timeout=600)
        self.tunnel: subprocess.Popen | None = None

    def close(self) -> None:
        if self.tunnel:
            self.tunnel.terminate()
            self.tunnel.wait()
            self.tunnel = None

    def wait_ready(self) -> None:
        self.close()  # A port-forward ends with its pod.
        if self.settings.get("forward"):
            self.tunnel = subprocess.Popen(self.settings["forward"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(180):
            try:
                if self.client.get("/health", timeout=5).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(5)
        raise RuntimeError("the model did not become ready in 15 minutes")

    def reset(self) -> bool:
        return self.client.post("/reset_prefix_cache").status_code == 200

    def counters(self) -> dict[str, float]:
        values = dict.fromkeys(COUNTERS.values(), 0.0)
        for line in self.client.get("/metrics").raise_for_status().text.splitlines():
            if name := COUNTERS.get(line.split("{")[0].split(" ")[0]):
                values[name] += float(line.rsplit(" ", 1)[1])
        return values

    def ask(self, prompt: str) -> dict:
        body = {"model": self.settings["model"], "messages": [{"role": "user", "content": prompt}], "stream": True,
                "stream_options": {"include_usage": True}, **self.settings["sampling"]}
        started, first, text, usage = time.perf_counter(), None, "", {}
        with self.client.stream("POST", "/v1/chat/completions", json=body) as response:
            if response.is_error:
                raise RuntimeError(f"model returned {response.status_code}: {response.read().decode()[:300]}")
            for line in response.iter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                chunk = json.loads(line[6:])
                if "error" in chunk:
                    raise RuntimeError(f"model stream failed: {chunk['error']}")
                usage = chunk.get("usage") or usage
                part = "".join(choice["delta"].get("content") or "" for choice in chunk.get("choices", []))
                first = first or (time.perf_counter() if part else None)
                text += part
        if first is None:
            raise RuntimeError("the model returned no text")
        return {"text": text, "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
                "first_token_seconds": round(first - started, 3), "seconds": round(time.perf_counter() - started, 3)}


def _usage(run: Callable[[list[str]], str], command: list[str]) -> tuple[float, int]:
    """Read CPU seconds and peak memory from the container's own cpu.stat and memory.peak files."""

    lines = run(command).split("\n")
    cpu = next(int(line.split()[1]) for line in lines if line.startswith("usage_usec"))
    return cpu / 1e6, next(int(line) for line in reversed(lines) if line.strip().isdigit())


def _serving_arm(recipe: dict, settings: dict, facts: dict[str, list[str]], model: Model, run: Callable[[list[str]], str]) -> dict:
    cpu_before, _ = _usage(run, settings["usage"])
    started, began, first_counters = _now(), time.perf_counter(), model.counters()
    for prompt in recipe["priming"]:
        model.ask(prompt)
    rows = []
    for phase in ("warm", "cold"):
        for item in recipe[phase]:
            if phase == "cold" and not model.reset():
                raise RuntimeError("the model did not reset its prefix cache")
            before, at = model.counters(), _now()
            reply = model.ask(item["prompt"])
            rows.append({"id": item["id"], "phase": phase, "at": at, **reply,
                         "cache_hit_tokens": model.counters()["hits"] - before["hits"],
                         "missing_facts": [fact for fact in facts[item["case_id"]] if fact not in reply["text"]]})
    wall, last_counters = time.perf_counter() - began, model.counters()
    cpu_after, peak = _usage(run, settings["usage"])
    phases = {phase: {name: _spread([row[name] for row in rows if row["phase"] == phase]) for name in ("first_token_seconds", "seconds")}
              for phase in ("warm", "cold")}
    cost = settings["hourly_cost"] * wall / 3600 if settings.get("hourly_cost") else None
    return {"started_at": started, "ended_at": _now(), "wall_seconds": wall, "cpu_seconds": cpu_after - cpu_before,
            "peak_memory_bytes": peak, "cache_hit_tokens": last_counters["hits"] - first_counters["hits"],
            "cache_query_tokens": last_counters["queries"] - first_counters["queries"],
            "output_tokens_per_second": sum(row["completion_tokens"] for row in rows) / sum(row["seconds"] for row in rows),
            "facts_missing": sum(len(row["missing_facts"]) for row in rows),
            "facts_expected": sum(len(facts[item["case_id"]]) for phase in ("warm", "cold") for item in recipe[phase]),
            "cost": cost, "cost_per_100_replies": cost / len(rows) * 100 if cost is not None else None, **phases, "requests": rows}


def serving(recipe: dict, settings: dict, *, model: Model | None = None, run: Callable[[list[str]], str] = run_command) -> dict:
    """E05: the same requests with the prefix cache off, then on."""

    facts = {key: DRIFT_FACTS if key.startswith("D") else case.get("facts", []) for key, case in load_cases().items()}
    sampling = {"max_tokens": recipe["max_new_tokens"], **{key: recipe[key] for key in ("temperature", "top_p", "seed")}}
    model = model or Model({**settings, "sampling": sampling})
    arms = {}
    try:
        for name in recipe["arms"]:
            for command in settings["arms"][name]:
                run(command)
            model.wait_ready()
            arms[name] = _serving_arm(recipe, settings, facts, model, run)
    finally:
        for command in settings["restore"]:
            run(command)
        if isinstance(model, Model):
            model.close()
    off, on = (arms[name] for name in recipe["arms"])
    change = lambda phase, name: _change(off[phase][name]["median"], on[phase][name]["median"])
    return {"phase": "serving", "sampling": sampling, "arms": arms, "historical_reference_percent": -5,
            "warm_first_token_change_percent": change("warm", "first_token_seconds"),
            "warm_total_change_percent": change("warm", "seconds"),
            "cold_first_token_change_percent": change("cold", "first_token_seconds"),
            "same_answers": [row["text"] for row in off["requests"]] == [row["text"] for row in on["requests"]],
            "passed": off["cache_hit_tokens"] == 0 and on["facts_missing"] <= off["facts_missing"]}


def agent_startup(recipe: dict, settings: dict, *, ask: Callable[[dict], tuple[int, list[str], dict]],
                  run: Callable[[list[str]], str] = run_command, sleep: Callable[[float], None] = time.sleep,
                  clock: Callable[[], float] = time.monotonic) -> dict:
    """E26: the first valid reply with no ready worker, and with one ready worker per agent."""

    pools, objects = settings["pools"], settings.get("scaled_objects", [])

    def kubectl(*arguments: str) -> str:
        return run(["kubectl", "--kubeconfig", settings["kubeconfig"], "--context", settings["context"],
                    "-n", settings["namespace"], *arguments]).strip()

    def scale(count: int) -> None:
        for pool in pools:
            kubectl("scale", f"workerpools.ate.dev/{pool}", f"--replicas={count}")

    def ready() -> int:
        """The lowest number of ready workers over all pools."""
        return min(int(kubectl("get", f"deployment/{pool}-deployment", "-o", "jsonpath={.status.readyReplicas}") or 0) for pool in pools)

    def gone() -> bool:
        return all(kubectl("get", f"deployment/{pool}-deployment", "-o", "jsonpath={.status.replicas}") in ("", "0") for pool in pools)

    def wait(done: Callable[[], bool]) -> None:
        deadline = clock() + 600
        while not done():
            if clock() > deadline:
                raise RuntimeError("the workers did not change in 10 minutes")
            sleep(2)

    def sample(case: dict, workers: int) -> dict:
        scale(1)
        wait(lambda: ready() >= 1)
        ask(case)  # Not measured. It gives both arms the same model prompt cache, and primes the ready worker.
        if workers == 0:
            scale(0)
            wait(gone)
        sleep(recipe["prearrival_seconds"])
        arrival, at, attempts, reply = clock(), _now(), [], None
        if workers == 0:
            scale(1)  # The test asks for the worker itself. The autoscaler would add up to one polling interval.
        while reply is None and clock() - arrival < REPLY_LIMIT_SECONDS:
            sent = clock()
            status, errors, trace = ask(case)
            attempts.append({"sent_seconds": sent - arrival, "reply_seconds": clock() - arrival, "status": status,
                             "errors": errors, "workers_ready": ready(), **trace})
            if errors:
                sleep(2)
            else:
                reply = clock() - arrival
        started = [json.loads(kubectl("get", "pods", "-l", f"ate.dev/worker-pool={pool}", "-o", "json") or "{}") for pool in pools]
        paid = (reply or clock() - arrival) + (recipe["prearrival_seconds"] if workers else 0)
        return {"id": case["id"], "ready_workers_at_arrival": workers, "arrived_at": at, "first_valid_reply_seconds": reply,
                "worker_seconds": paid * len(pools), "attempts": attempts,
                "cost": paid * len(pools) * settings["hourly_cost"] / 3600 if settings.get("hourly_cost") else None,
                "workers": [{"pod": pod["metadata"]["name"], "conditions": {
                    item["type"]: item["lastTransitionTime"] for item in pod["status"].get("conditions", []) if item["status"] == "True"}}
                    for answer in started for pod in answer.get("items", [])]}

    original = {pool: int(kubectl("get", f"workerpools.ate.dev/{pool}", "-o", "jsonpath={.spec.replicas}")) for pool in pools}
    samples = []
    try:
        for name in objects:
            kubectl("annotate", f"scaledobject/{name}", "autoscaling.keda.sh/paused=true", "--overwrite")
        for index, case in enumerate(recipe["pairs"]):
            for workers in (0, 1) if index % 2 == 0 else (1, 0):
                samples.append(sample(case, workers))
    finally:
        for pool, count in original.items():
            kubectl("scale", f"workerpools.ate.dev/{pool}", f"--replicas={count}")
        for name in objects:
            kubectl("annotate", f"scaledobject/{name}", "autoscaling.keda.sh/paused-")
    times = {workers: _spread([row["first_valid_reply_seconds"] for row in samples
                               if row["ready_workers_at_arrival"] == workers and row["first_valid_reply_seconds"] is not None])
             for workers in (0, 1)}
    medians = [spread["median"] if (spread := times[workers]) else None for workers in (0, 1)]
    return {"phase": "agent-startup", "original_replicas": original, "samples": samples,
            "no_ready_worker": times[0], "one_ready_worker": times[1], "startup_change_percent": _change(*medians),
            "historical_reference_percent": -20, "passed": all(row["first_valid_reply_seconds"] is not None for row in samples)}


def chat_case(known: dict, message: str) -> dict:
    """Turn a case into a chat question. Chat sends no category filter, so its answer may cite other documents too."""

    return {**known, "operation": "chat", "category": None, "message": message, "request": {"message": message}}


def chat_asker(release: dict) -> Callable[[dict], tuple[int, list[str], dict]]:
    """Send one start-up question to the chat service and check the whole answer."""

    cases = load_cases()

    def ask(pair: dict) -> tuple[int, list[str], dict]:
        case = chat_case(cases[pair["id"].removesuffix("b")], pair["message"])
        status, body, trace = http_request(case, {key: value for key, value in release.items() if key != "trace_readback_url"})
        return status, judge(case, status, body), {"request_id": trace["request_id"], "agent_task_id": trace["agent_task_id"]}

    return ask


def run_live(phase: str, recipe: dict, release: dict) -> dict:
    if phase == "serving":
        report = serving(recipe, release["serving"])
    else:
        report = agent_startup(recipe, release["agent_startup"], ask=chat_asker(release))
    return {**report, "evidence_kind": release.get("evidence_kind", "http")}
