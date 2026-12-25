from __future__ import annotations

from scripts.llm.operational_evaluation import fixture_request, fixture_search, load_cases


def test_load_distinguishes_valid_answer_from_successful_abstention(monkeypatch):
    monkeypatch.setenv("LOCUST_SKIP_MONKEY_PATCH", "1")
    from runpy import run_path
    from pathlib import Path

    locust = run_path(str(Path(__file__).with_name("locustfile.py")))
    checker = locust["response_errors"]
    known, empty = (load_cases()[key] for key in ("K01", "A01"))
    known_body = fixture_search(known["request"])
    empty_body = fixture_search(empty["request"])
    assert checker(known, 200, known_body) == []
    assert checker(empty, 200, empty_body) == []
    assert checker(known, 200, empty_body)
    assert checker(empty, 503, empty_body)
    assert checker(known, 200, [])


def test_typed_timeout_fixture_is_separate_from_load():
    case = load_cases()["K01"]
    request = {**case["request"], "query": "L05 fixture dependency timeout"}
    status, body, _ = fixture_request({**case, "request": request})
    assert status == 503
    assert body["code"] == "dependency_timeout"
