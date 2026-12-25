"""Counted retrieval workload for Locust's native reports."""

import os

import gevent
from gevent.event import Event
from locust import HttpUser, constant, events, task
from locust.exception import StopUser
from locust.stats import CSV_STATS_FLUSH_INTERVAL_SEC, CSV_STATS_INTERVAL_SEC

from scripts.llm.operational_evaluation import ENDPOINTS, INDEX, judge, load_cases


def response_errors(case, status, body):
    return judge(case, status, body) if isinstance(body, dict) else ["expected a JSON object"]


@events.init.add_listener
def initialize(environment, **_):
    environment.stage_ready = Event()
    environment.finished_users = 0
    environment.expected_users = int(os.environ.get("EDAI2_LOCUST_EXPECTED_USERS", "1"))
    environment.requests_per_user = int(os.environ.get("EDAI2_LOCUST_REQUESTS_PER_USER", "100"))
    if (environment.expected_users, environment.requests_per_user) not in {(1, 100), (5, 20)}:
        raise ValueError("expected one user × 100 requests or five users × 20 requests")
    if os.environ.get("EDAI2_LOCUST_INDEX_VERSION", INDEX) != INDEX:
        raise ValueError("the configured index differs from the frozen citation fixture")
    environment.cases = load_cases()


@events.spawning_complete.add_listener
def starting_line(user_count, **kwargs):
    environment = kwargs.get("environment") or starting_line.environment
    if user_count == environment.expected_users:
        environment.stage_ready.set()


@events.init.add_listener
def bind_environment(environment, **_):
    # Locust's local runner does not pass environment to spawning_complete.
    starting_line.environment = environment


class RetrievalUser(HttpUser):
    wait_time = constant(1)

    def on_start(self):
        self.attempts = 0
        if not self.environment.stage_ready.wait(timeout=15):
            self.environment.process_exit_code = 1
            raise StopUser()

    @task
    def search(self):
        empty = self.attempts % 5 == 4
        case = self.environment.cases["A01" if empty else "K01"]
        name = "typed_abstention" if empty else "verified_citations"
        credential = os.environ.get("EDAI2_LOCUST_BEARER_ENV")
        headers = {"Authorization": f"Bearer {os.environ[credential]}"} if credential else None
        with self.client.post(ENDPOINTS["retrieval"], json=case["request"], name=name,
                              headers=headers, timeout=5, catch_response=True) as response:
            try:
                errors = response_errors(case, response.status_code, response.json())
            except ValueError:
                errors = ["missing or malformed JSON response"]
            if errors:
                response.failure(" | ".join(errors))
            else:
                response.success()
        self.attempts += 1
        if self.attempts == self.environment.requests_per_user:
            self.environment.finished_users += 1
            if self.environment.finished_users == self.environment.expected_users:
                # Give the native periodic writer a final write and flush tick after the last request.
                gevent.spawn_later(CSV_STATS_FLUSH_INTERVAL_SEC + 2 * CSV_STATS_INTERVAL_SEC,
                                   self.environment.runner.quit)
            raise StopUser()


@events.quitting.add_listener
def require_completed_stage(environment, **_):
    expected = {"verified_citations": 80, "typed_abstention": 20}
    if any(environment.stats.get(name, "POST").num_requests != count for name, count in expected.items()):
        environment.process_exit_code = 1
