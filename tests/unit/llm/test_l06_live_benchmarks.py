from __future__ import annotations

import subprocess
import sys

import pytest

from scripts.llm import live_benchmarks as live

RECIPE = {
    "priming": ["p1", "p2"], "arms": ["prefix-cache-off", "prefix-cache-on"],
    "warm": [{"id": "K02-1-0", "case_id": "K02", "prompt": "window?"}, {"id": "D01-1-0", "case_id": "D01", "prompt": "drift?"}],
    "cold": [{"id": "K02-1-0", "case_id": "K02", "prompt": "window?"}],
    "max_new_tokens": 128, "temperature": 0, "top_p": 1, "seed": 1,
}
SERVING = {
    "base_url": "http://model", "model": "m", "hourly_cost": 0.36, "usage": ["usage"], "restore": [["restore"]],
    "arms": {"prefix-cache-off": [["set", "off"], ["wait"]], "prefix-cache-on": [["set", "on"]]},
}


class Model:
    """A model that answers faster when its cache is on and the prompt was seen before."""

    def __init__(self, *, reset: bool = True) -> None:
        self.log: list = []
        self.cache_on, self.seen, self.hits, self.reset_works = False, set(), 0, reset

    def run(self, command: list[str]) -> str:
        self.log.append(" ".join(command))
        if command[0] == "set":
            self.cache_on, self.seen = command[1] == "on", set()
        return "usage_usec 2000000\n5000\n" if command == ["usage"] else ""

    def wait_ready(self) -> None:
        pass

    def reset(self) -> bool:
        self.log.append("reset")
        self.seen = set()
        return self.reset_works

    def counters(self) -> dict:
        return {"queries": 10.0 * len(self.log), "hits": float(self.hits)}

    def ask(self, prompt: str) -> dict:
        self.log.append(prompt)
        hit = self.cache_on and prompt in self.seen
        self.seen.add(prompt)
        self.hits += 7 if hit else 0
        return {"text": "seven UTC calendar days, each order ID once. PSI 0.120527 for 11,966 customers", "prompt_tokens": 50,
                "completion_tokens": 9, "first_token_seconds": 1.0 if hit else 4.0, "seconds": 2.0 if hit else 5.0}


def test_serving_measures_both_arms_with_the_same_work_and_puts_the_model_back() -> None:
    model = Model()
    report = live.serving(RECIPE, SERVING, model=model, run=model.run)

    arm = ["p1", "p2", "window?", "drift?", "reset", "window?", "usage"]
    assert model.log == ["set off", "wait", "usage", *arm, "set on", "usage", *arm, "restore"]
    assert report["passed"]
    off, on = (report["arms"][name] for name in RECIPE["arms"])
    assert off["cache_hit_tokens"] == 0
    assert [row["phase"] for row in on["requests"]] == ["warm", "warm", "cold"]
    assert on["requests"][0]["missing_facts"] == [] and on["requests"][0]["cache_hit_tokens"] == 0
    assert on["warm"]["first_token_seconds"] == {"median": 4.0, "p95": 4.0, "range": [4.0, 4.0]}
    assert report["same_answers"] is True
    assert report["warm_first_token_change_percent"] == 0


@pytest.mark.parametrize("fault", ["reset", "ask"])
def test_serving_restores_the_model_after_a_failure(fault: str) -> None:
    model = Model(reset=fault != "reset")
    if fault == "ask":
        model.ask = lambda prompt: (_ for _ in ()).throw(OSError("model stopped"))  # type: ignore[method-assign]

    with pytest.raises((OSError, RuntimeError)):
        live.serving(RECIPE, SERVING, model=model, run=model.run)
    assert model.log[-1] == "restore"


STARTUP = {"kubeconfig": "kc", "context": "ctx", "namespace": "edai2", "pools": ["a", "b"], "scaled_objects": ["a", "b"]}


class Cluster:
    """Two worker pools that need 20 seconds to start, and agents that answer only with ready workers."""

    def __init__(self) -> None:
        self.now, self.replicas, self.ready_at, self.log = 0.0, {"a": 2, "b": 3}, {"a": 0.0, "b": 0.0}, []

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def run(self, command: list[str]) -> str:
        assert command[:7] == ["kubectl", "--kubeconfig", "kc", "--context", "ctx", "-n", "edai2"]
        action, target = command[7], command[8]
        if command[7:9] == ["get", "pods"]:
            return ""
        if action == "get":
            name = target.split("/")[1].removesuffix("-deployment")
            if target.startswith("workerpool"):
                return str(self.replicas[name])
            return str(self.replicas[name]) if self.now >= self.ready_at[name] and self.replicas[name] else ""
        self.log.append((round(self.now), " ".join(command[7:])))
        if action == "scale":
            name, count = target.split("/")[1], int(command[9].split("=")[1])
            if count > self.replicas[name]:
                self.ready_at[name] = self.now + 20
            self.replicas[name] = count
        return ""

    def ask(self, case: dict) -> tuple[int, list[str], dict]:
        ready = all(self.replicas[name] and self.now >= self.ready_at[name] for name in self.replicas)
        self.now += 10
        return 200, [] if ready else ["wrong safety action"], {"request_id": "r"}


def test_startup_times_the_first_valid_reply_and_restores_the_pools() -> None:
    cluster = Cluster()
    pairs = [{"id": "K01", "message": "one"}, {"id": "D04", "message": "two"}]
    report = live.agent_startup({"pairs": pairs, "prearrival_seconds": 60}, STARTUP, ask=cluster.ask, run=cluster.run,
                                sleep=cluster.sleep, clock=lambda: cluster.now)

    assert [(row["id"], row["ready_workers_at_arrival"]) for row in report["samples"]] == [("K01", 0), ("K01", 1), ("D04", 1), ("D04", 0)]
    cold, warm = report["samples"][0], report["samples"][1]
    assert warm["first_valid_reply_seconds"] == 10 and len(warm["attempts"]) == 1
    assert cold["first_valid_reply_seconds"] > 20 and [bool(item["errors"]) for item in cold["attempts"]][-1] is False
    assert len(cold["attempts"]) > 1
    assert report["passed"] and report["startup_change_percent"] < 0
    assert cluster.replicas == {"a": 2, "b": 3}
    actions = [action for _, action in cluster.log]
    assert actions[:2] == ["annotate scaledobject/a autoscaling.keda.sh/paused=true --overwrite",
                           "annotate scaledobject/b autoscaling.keda.sh/paused=true --overwrite"]
    assert actions[-2:] == ["annotate scaledobject/a autoscaling.keda.sh/paused-", "annotate scaledobject/b autoscaling.keda.sh/paused-"]


def test_startup_primes_the_model_for_both_arms() -> None:
    """The model keeps a prompt cache. Without this, the cold arm would also pay for an uncached prompt."""
    cluster, asked = Cluster(), []

    def ask(case: dict) -> tuple[int, list[str], dict]:
        asked.append(len([action for _, action in cluster.log if action.startswith("scale") and action.endswith("=0")]))
        return cluster.ask(case)

    report = live.agent_startup({"pairs": [{"id": "K01", "message": "one"}], "prearrival_seconds": 60}, STARTUP, ask=ask,
                                run=cluster.run, sleep=cluster.sleep, clock=lambda: cluster.now)
    assert report["samples"][0]["ready_workers_at_arrival"] == 0
    assert asked[0] == 0 and asked[1] == 2  # One question before the two pools go to zero, then the measured one.


def test_startup_restores_the_pools_after_a_failure() -> None:
    cluster = Cluster()

    def broken(case: dict) -> tuple[int, list[str], dict]:
        raise RuntimeError("stop")

    with pytest.raises(RuntimeError):
        live.agent_startup({"pairs": [{"id": "K01", "message": "one"}], "prearrival_seconds": 60}, STARTUP, ask=broken,
                           run=cluster.run, sleep=cluster.sleep, clock=lambda: cluster.now)
    assert cluster.replicas == {"a": 2, "b": 3}
    assert cluster.log[-1][1].endswith("paused-")


def test_a_sample_without_a_valid_reply_fails_the_report() -> None:
    cluster = Cluster()
    report = live.agent_startup({"pairs": [{"id": "K01", "message": "one"}], "prearrival_seconds": 60}, STARTUP,
                                ask=lambda case: (cluster.sleep(100), (200, ["wrong"], {}))[1],
                                run=cluster.run, sleep=cluster.sleep, clock=lambda: cluster.now)
    assert not report["passed"]
    assert report["samples"][0]["first_valid_reply_seconds"] is None
    assert report["startup_change_percent"] is None


def test_live_command_needs_the_release_inputs() -> None:
    result = subprocess.run([sys.executable, "scripts/llm/benchmark_inference.py", "--recipe", "v2", "--phase", "serving"],
                            capture_output=True, text=True)
    assert result.returncode == 2 and "--release-inputs" in result.stderr
