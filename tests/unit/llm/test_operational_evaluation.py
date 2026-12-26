from __future__ import annotations

from pathlib import Path

import yaml

from scripts.llm import operational_evaluation as evaluation


def test_same_status_distinguishes_a_cited_answer_from_an_abstention() -> None:
    cases = evaluation.load_cases()
    known, empty = cases["K01"], cases["A01"]
    body = evaluation.fixture_search(empty["request"])
    assert evaluation.judge(empty, 200, body) == []
    assert evaluation.judge(known, 200, body)
    body = evaluation.fixture_search(known["request"])
    assert evaluation.judge(known, 200, body) == []
    body["matches"][0]["content"] += " altered"
    assert evaluation.judge(known, 200, body)


def test_operational_cases_are_observed_and_complete() -> None:
    report = evaluation.run_cases(evaluation.load_cases(), evaluation.fixture_request)
    assert report["passed"]
    assert len(report["observations"]) == 20
    assert report["benchmarks"]["generation_p95_ms"]["observed"] is None
    assert report["benchmarks"]["safety_pass_rate"]["attempts"] == 4


def test_invalid_observations_are_retained_before_aggregation() -> None:
    cases = evaluation.load_cases()
    for key, body in (("K01", {"matches": None}), ("D04", {"claims": [None]})):
        report = evaluation.run_cases({key: cases[key]}, lambda case: (200, body, {}))
        assert not report["passed"]
        assert report["observations"][0]["status"] == 200
        assert report["observations"][0]["body"] == body


def test_operational_workloads_preserve_pair_counts_and_assignment() -> None:
    from scripts.llm.operational_experiments import benchmark_recipe, paired_sessions
    from vina_bim_shop.llm.routing import stable_bucket
    from uuid import UUID

    assert len(benchmark_recipe("serving")["warm"]) == 40
    assert len(benchmark_recipe("serving")["cold"]) == 5
    assert len(benchmark_recipe("agent-startup")["pairs"]) == 6
    for kind in ("agent", "model"):
        pairs = paired_sessions(kind, "fixture-run", evaluation.load_cases())
        later = paired_sessions(kind, "later-run", evaluation.load_cases())
        assert len(pairs) == 60
        assert len({sample["session_id"] for pair in pairs for sample in pair}) == 120
        assert {sample["session_id"] for pair in pairs for sample in pair}.isdisjoint(
            sample["session_id"] for pair in later for sample in pair
        )
        for pair in pairs:
            assert pair[0]["case"]["message"] == pair[1]["case"]["message"]
            for sample in pair:
                assert (stable_bucket(f"{kind}_exp_v1", UUID(sample["session_id"])) >= 90) == (sample["arm"] == "b")


def test_the_runner_waits_longer_than_the_chat_service() -> None:
    values = yaml.safe_load(Path("infra/helm/edai2/values/coordinator-agent.yaml").read_text(encoding="utf-8"))
    deadline = next(item["value"] for item in values["env"] if item["name"] == "EDAI2_CHAT_DEADLINE_SECONDS")

    assert evaluation.REQUEST_TIMEOUT_SECONDS > float(deadline)


def test_chat_cases_do_not_expect_the_filter_of_a_direct_search() -> None:
    from scripts.llm import live_benchmarks
    from scripts.llm.operational_experiments import paired_sessions

    cases = evaluation.load_cases()
    unfiltered = evaluation.SearchResponse.model_validate(evaluation.fixture_search({"effective_at": "2026-12-02T10:38:20Z"}))
    assert len({match.citation.category for match in unfiltered.matches}) == 3
    chat = next(sample["case"] for pair in paired_sessions("agent", "run", cases) for sample in pair if sample["case"]["id"] == "K08")
    assert evaluation.check_search(unfiltered, chat) == []
    assert evaluation.check_search(unfiltered, live_benchmarks.chat_case(cases["K08"], cases["K08"]["message"])) == []

    without_runbook = unfiltered.model_copy(update={"matches": [m for m in unfiltered.matches if m.citation.category != "runbook"]})
    assert "missing expected citation" in evaluation.check_search(without_runbook, chat)
    assert evaluation.check_search(unfiltered, cases["K08"])
