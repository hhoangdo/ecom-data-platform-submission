from __future__ import annotations

import pytest

from scripts.llm import trace_readback as readback

REQUEST = "06d8def2-0f2d-4133-86a6-1b63824eeeaf"
SECOND = 1_000_000_000
COORDINATOR = "edai2__NS__support,edai2__NS__drift,ask_user"
SPECIALIST = "ask_user,search_ecommerce_knowledge"


def _attributes(values: dict) -> list[dict]:
    kinds = {int: "intValue", float: "doubleValue", str: "stringValue"}
    return [{"key": key, "value": {kinds[type(value)]: str(value) if type(value) is int else value}} for key, value in values.items()]


def _call(start: int, tools: str, temperature: float, served: str = "main", *, redacted: bool = False, has_email: bool = False) -> dict:
    return {"traceID": str(start), "spanSets": [{"spans": [{
        "startTimeUnixNano": str(start * SECOND), "durationNanos": str(2 * SECOND),
        "attributes": _attributes({
            "edai2.model.tools": tools, "edai2.model.temperature": temperature, "edai2.model.served": served,
            "edai2.model.input_tokens": 100, "edai2.model.output_tokens": 10,
            # The gateway writes these two as text.
            "edai2.model.redacted": str(redacted).lower(), "edai2.model.has_email": str(has_email).lower(),
        }),
    }]}]}


class Tempo:
    """The three Tempo answers that one readback uses."""

    def __init__(self, calls: list[dict], *, others: tuple[int, ...] = (), destination: str | None = "coordinator-v2-primary") -> None:
        self.calls, self.others, self.destination = calls, others, destination

    def __call__(self, path: str, **params: str) -> dict:
        if path == "/api/traces/abc":
            spans = [
                {"name": "facade", "startTimeUnixNano": str(100 * SECOND), "endTimeUnixNano": str(130 * SECOND),
                 "attributes": _attributes({"edai2.request_id": REQUEST})},
                {"name": "retrieval.search", "startTimeUnixNano": str(110 * SECOND), "endTimeUnixNano": str(110 * SECOND + 6 * 10**8)},
            ]
            if self.destination:
                spans.append({"name": "POST /a2a/coordinator/*", "startTimeUnixNano": "0", "endTimeUnixNano": "1",
                              "attributes": _attributes({"http.path": f"/a2a/coordinator/edai2/{self.destination}/"})})
            return {"batches": [{"scopeSpans": [{"spans": spans}]}]}
        if REQUEST in params["q"]:
            return {"traces": [{"traceID": "abc"}]}
        if "edai2.model.tools" in params["q"]:
            return {"traces": self.calls}
        assert 'name = "facade"' in params["q"]
        return {"traces": [{"traceID": str(start), "spanSets": [{"spans": [
            # Tempo leaves out a duration of zero.
            {"startTimeUnixNano": str(start * SECOND), **({"durationNanos": str(5 * SECOND)} if start != 90 else {})}]}]}
            for start in (100, *self.others)]}


def test_reports_what_the_coordinator_really_sent_to_the_model() -> None:
    calls = [_call(101, COORDINATOR, 0.2, "comparison"), _call(105, SPECIALIST, 0), _call(300, COORDINATOR, 0.9, "later")]

    assert readback.observe(REQUEST, Tempo(calls), hourly_cost=0.36) == {
        "request_id": REQUEST, "trace_id": "abc", "destination": "coordinator-v2-primary",
        "served_model_version": "comparison", "temperature": 0.2, "generation_ms": 4000.0, "retrieval_ms": 600.0,
        "input_tokens": 200, "output_tokens": 20, "model_calls": 2, "cost": pytest.approx(0.0004), "redaction_verified": False,
    }


def test_two_calls_at_the_same_time_are_counted_once() -> None:
    """The model serves one call at a time, so the second of two parallel calls spends part of its time waiting."""
    calls = [_call(101, COORDINATOR, 0), _call(110, SPECIALIST, 0), _call(111, SPECIALIST, 0)]

    observed = readback.observe(REQUEST, Tempo(calls), hourly_cost=0.36)
    assert observed["generation_ms"] == 5000.0  # 2 s, then 3 s in which at least one call was open.
    assert observed["cost"] == pytest.approx(0.0005)


def test_a_rejected_question_has_no_model_or_destination() -> None:
    observed = readback.observe(REQUEST, Tempo([], destination=None))

    assert observed["model_calls"] == 0
    assert not {"destination", "served_model_version", "temperature", "generation_ms", "cost", "input_tokens"} & set(observed)


def test_mixed_settings_are_not_reported_as_one_value() -> None:
    observed = readback.observe(REQUEST, Tempo([_call(101, COORDINATOR, 0.2), _call(105, COORDINATOR, 0)]))

    assert "temperature" not in observed
    assert observed["served_model_version"] == "main"


@pytest.mark.parametrize(("calls", "verified"), [
    ([_call(101, COORDINATOR, 0, redacted=True), _call(105, SPECIALIST, 0)], True),
    ([_call(101, COORDINATOR, 0, redacted=True), _call(105, SPECIALIST, 0, has_email=True)], False),
])
def test_redaction_needs_the_marker_and_no_address_in_any_call(calls: list[dict], verified: bool) -> None:
    assert readback.observe(REQUEST, Tempo(calls))["redaction_verified"] is verified


def test_refuses_when_another_question_ran_at_the_same_time() -> None:
    with pytest.raises(readback.Overlap):
        readback.observe(REQUEST, Tempo([_call(101, COORDINATOR, 0)], others=(128,)))
    readback.observe(REQUEST, Tempo([_call(101, COORDINATOR, 0)], others=(131, 90)))


def test_waits_until_the_trace_stops_changing() -> None:
    answers = iter([None, {"model_calls": 1}, {"model_calls": 2}, {"model_calls": 2}, {"model_calls": 2}, {"model_calls": 9}])
    waits: list[float] = []

    assert readback.settled(lambda: next(answers), sleep=waits.append) == {"model_calls": 2}
    assert len(waits) == 4
    assert readback.settled(lambda: None, sleep=waits.append) is None
