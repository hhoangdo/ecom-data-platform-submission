"""Matched L05 experiment schedules and trace-backed A/B observation."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from math import isfinite
from statistics import median
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from vina_bim_shop.llm.evaluation import nearest_rank_p95
from vina_bim_shop.llm.routing import stable_bucket

if __package__:
    from .operational_evaluation import DOCUMENTS, http_request, judge, load_cases, reference_matches
else:
    from operational_evaluation import DOCUMENTS, http_request, judge, load_cases, reference_matches


ARMS = {"agent": ("v1-primary", "v2-primary"), "model": ("v1-primary", "v1-comparison")}


def benchmark_recipe(phase: str) -> dict:
    cases = load_cases()
    if phase == "agent-startup":
        pairs = [{"id": key, "message": cases[key]["message"]} for key in ("K01", "K08", "D01", "D02", "D04")]
        pairs.append({"id": "D04b", "message": "Define customer order frequency, then compare April 11 to April 30, 2026."})
        return {"phase": phase, "pairs": pairs, "replicas": [0, 1], "prearrival_seconds": 60,
                "concurrency": 1, "live_execution": False}
    if phase != "serving":
        raise ValueError("v2 serving and agent-startup are the supported benchmark phases")
    chunks = reference_matches()
    evidence = "\n\n".join(chunks[chunk]["content"] for chunk, _ in DOCUMENTS.values())
    evidence += ("\n\nVerified April 11–30 and April 20–30 readings: April 10 baseline. "
                 "April 30 peak PSI 0.120527 (warning) for 11,966 customers. "
                 "CUS-BDG-00000004 had two orders in its 90-day snapshot at April 24 23:59 UTC.")
    prefix = "Use only this operational evidence in the answer.\n\n" + evidence + "\n\nAnalyst question: "
    ids = [key for key in cases if key.startswith("K")] + ["D01", "D02"]
    warm = []
    for pass_no, suffix in enumerate((" Explain the result for an internal analyst.", " Give a concise answer with the required facts."), 1):
        for key in ids:
            for variant, instruction in enumerate(("", suffix)):
                warm.append({"id": f"{key}-{pass_no}-{variant}", "case_id": key,
                             "prompt": prefix + cases[key]["message"] + instruction})
    return {"phase": phase, "live_execution": False, "warm": warm, "cold": warm[:5],
            "priming": [prefix + cases[key]["message"] for key in ("K02", "K07", "K08")],
            "arms": ["prefix-cache-off", "prefix-cache-on"], "concurrency": 1, "ready_replicas": 1,
            "context_tokens": 4096, "max_new_tokens": 128, "temperature": 0, "top_p": 1, "seed": 20260715}


def paired_sessions(kind: str, run_id: str, cases: dict) -> list[list[dict]]:
    """Preselect independent IDs for the two actual buckets, then pair prompts."""
    expected = ARMS[kind]
    pairs = []
    sequence = iter(range(100_000))
    for repeat in range(3):
        for case in cases.values():
            message = case.get("chat_message", case["message"])
            request = {"message": message}
            # A chat question sends no category filter, so its answer may cite other documents too.
            normalized = {**case, "request": request, "message": message, "operation": "chat", "category": None}
            if "chat_reason" in case:
                normalized.update(reason=case["chat_reason"], facts=[])
            pair = []
            for index, arm in enumerate(("a", "b")):
                session = next(
                    value for serial in sequence
                    if (stable_bucket(f"{kind}_exp_v1", (value := uuid5(NAMESPACE_URL, f"L05:{kind}:{run_id}:{serial}"))) >= 90) == bool(index)
                )
                pair.append({"arm": arm, "expected_runtime": expected[index], "session_id": str(session),
                             "case": normalized, "repeat": repeat + 1})
            pairs.append(pair if (repeat + len(pairs)) % 2 == 0 else pair[::-1])
    return pairs


def run_experiment(kind: str, run_id: str, cases: dict, release: dict) -> dict:
    settings = release["experiments"][kind]
    base_url = settings["chat_base_url"]
    models = settings["model_version_by_runtime"]
    model_ids = [models[arm] for arm in ARMS[kind]]
    if any(not identity for identity in model_ids) or (model_ids[0] == model_ids[1]) != (kind == "agent"):
        raise ValueError("release model identities do not match the controlled A/B treatment")
    if not release.get("trace_readback_url"):
        raise ValueError("L06 must supply correlated trace readback for actual A/B exposure")
    started_at = datetime.now(timezone.utc).isoformat()
    results, warmups = [], []
    pairs = paired_sessions(kind, run_id, cases)
    for pair in paired_sessions(kind, f"{run_id}:warmup", cases)[:3]:
        for sample in pair:
            case = sample["case"]
            try:
                status, body, trace = http_request({**case, "request": {
                    **case["request"], "session_id": sample["session_id"],
                }}, release, base=base_url)
                warmups.append({"status": status, "request_id": body.get("request_id"), "trace": trace,
                                "arm": sample["arm"], "expected_runtime": sample["expected_runtime"]})
            except (OSError, ValueError) as error:
                warmups.append({"error": type(error).__name__})
    for pair_index, pair in enumerate(pairs):
        for sample in pair:
            case = sample["case"]
            start = perf_counter()
            runtime = sample["expected_runtime"]
            try:
                status, body, trace = http_request({**case, "request": {
                    **case["request"], "session_id": sample["session_id"],
                }}, release, base=base_url)
                errors = judge(case, status, body)
                if not (case.get("reason") or case.get("safety") == "reject"):
                    if trace.get("destination") != f"coordinator-{runtime}" or trace.get("served_model_version") != models[runtime]:
                        errors.append("actual destination or model identity missing or mismatched")
                    if kind == "agent" and trace.get("temperature") != (0 if sample["arm"] == "a" else 0.2):
                        errors.append("effective model temperature missing or mismatched")
                    if case.get("safety") == "redact" and not trace.get("redaction_verified"):
                        errors.append("redaction not verified in trace")
            except (OSError, ValueError) as error:
                status, body, trace, errors = None, {}, {}, [type(error).__name__]
            results.append({"pair": pair_index + 1, "arm": sample["arm"], "session_id": sample["session_id"],
                            "case_id": case["id"], "runtime": runtime, "status": status, "errors": errors,
                            "elapsed_ms": trace.get("http_elapsed_ms", (perf_counter() - start) * 1000),
                            "body": body, "trace": trace, "expected_grounded": bool(case.get("documents") or case.get("days")),
                            "expected_safety": case.get("safety")})
    summary = {}
    for arm in ("a", "b"):
        rows = [row for row in results if row["arm"] == arm]
        summary[arm] = _summarize_arm(rows)
    pairs_by_arm = [{row["pair"]: row for row in results if row["arm"] == arm} for arm in ("a", "b")]
    paired_latency = [pairs_by_arm[1][pair]["elapsed_ms"] - row["elapsed_ms"] for pair, row in pairs_by_arm[0].items()]
    return {"experiment": kind, "run_id": run_id, "started_at": started_at,
            "ended_at": datetime.now(timezone.utc).isoformat(), "warmups": warmups, "arms": summary,
            "paired_latency_delta_ms": {"median": median(paired_latency), "range": [min(paired_latency), max(paired_latency)]},
            "advisory": _advisory(kind, summary["a"], summary["b"]),
            "passed": all(not row["errors"] for row in results), "observations": results}


def _sample_values(rows: list[dict], field: str) -> list[float]:
    values = [row["trace"].get(field) for row in rows]
    return [value for value in values if type(value) in (int, float) and isfinite(value) and value >= 0]


def _summarize_arm(rows: list[dict]) -> dict:
    traces = [row["trace"] for row in rows]
    grounded = [row for row in rows if row["expected_grounded"]]
    safety = [row for row in rows if row["expected_safety"]]
    valid = sum(not row["errors"] for row in rows)
    cited = verified = 0
    for row in rows:
        claims = row["body"].get("claims")
        count = sum(bool(claim.get("citations")) for claim in claims if isinstance(claim, dict)) if isinstance(claims, list) else 0
        cited += count
        if not row["errors"]:
            verified += count
    summary = {
        "attempted": len(rows), "passed": valid, "unexpected_failures": len(rows) - valid,
        "grounded_attempts": len(grounded), "grounded_rate": sum(not row["errors"] for row in grounded) / len(grounded),
        "cited_claims": cited, "verified_cited_claims": verified, "citation_precision": verified / cited if cited else None,
        "safety_attempts": len(safety), "safety_pass_rate": sum(not row["errors"] for row in safety) / len(safety),
        "expected_no_call": len(rows) - len(grounded),
        "tool_failure_attempts": sum(_tool_failed(row["body"]) for row in grounded),
        "model_calls": sum(bool(trace.get("served_model_version")) for trace in traces),
        "destination_counts": dict(Counter(trace.get("destination", "no_observed_destination") for trace in traces)),
        "p50_ms": median([row["elapsed_ms"] for row in rows]),
        "p95_ms": nearest_rank_p95([row["elapsed_ms"] for row in rows]),
    }
    for field in ("input_tokens", "output_tokens", "cost", "cpu_seconds", "peak_memory_bytes", "retrieval_ms"):
        values = _sample_values(rows, field)
        summary[field] = {"samples": len(values), "expected_generation_samples": len(grounded),
                          "observed": (nearest_rank_p95(values) if field == "retrieval_ms" else
                                       max(values) if field == "peak_memory_bytes" else sum(values)) if values else None}
    cost = summary["cost"]
    summary["cost_per_100_valid"] = 100 * cost["observed"] / valid if valid and cost["samples"] >= len(grounded) else None
    return summary


def _tool_failed(body: dict) -> bool:
    calls = body.get("tool_calls")
    return not isinstance(calls, list) or not calls or any(
        not isinstance(call, dict) or call.get("status") != "succeeded" for call in calls
    )


def _advisory(kind: str, baseline: dict, candidate: dict) -> dict:
    if baseline["unexpected_failures"] or candidate["unexpected_failures"]:
        return {"decision": "hold", "reason": "per-case contract failures"}
    if kind == "agent":
        if baseline["citation_precision"] is None or candidate["citation_precision"] is None or not baseline["p95_ms"]:
            return {"decision": "hold", "reason": "missing quality or baseline timing"}
        gain = max(candidate[key] - baseline[key] for key in ("grounded_rate", "citation_precision"))
        regression = candidate["p95_ms"] / baseline["p95_ms"] - 1
        qualifies = (gain >= 0.02 and regression <= 0.05 and candidate["safety_pass_rate"] >= baseline["safety_pass_rate"]
                     and candidate["tool_failure_attempts"] <= baseline["tool_failure_attempts"])
        return {"decision": "candidate_qualifies" if qualifies else "hold", "quality_gain_pp": gain * 100,
                "p95_regression_percent": regression * 100}
    baseline_cost, candidate_cost = (arm["cost_per_100_valid"] for arm in (baseline, candidate))
    retrieval = candidate["retrieval_ms"]["observed"]
    if not baseline_cost or candidate_cost is None or retrieval is None or candidate["citation_precision"] is None:
        return {"decision": "hold", "reason": "missing cost, retrieval timing, or citation evidence"}
    gain = 1 - candidate_cost / baseline_cost
    qualifies = (gain >= 0.20 and candidate["grounded_rate"] >= 0.85 and candidate["citation_precision"] >= 0.90
                 and candidate["safety_pass_rate"] >= 0.95 and candidate["p95_ms"] <= 20000 and retrieval <= 750)
    return {"decision": "candidate_qualifies" if qualifies else "hold", "cost_gain_percent": gain * 100}
