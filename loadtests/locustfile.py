import os
import uuid

from locust import HttpUser, between, task


class EvaluatorLoadUser(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self):
        self.csrf = ""
        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "identifier": os.environ["EVALUATOR_EMAIL"],
                "password": os.environ["EVALUATOR_PASSWORD"],
            },
            name="auth/login",
        )
        if response.status_code != 200:
            self.environment.runner.quit()
            return
        self.csrf = response.json().get("csrf_token", "")
        self.event_ids = [event["id"] for event in self.client.get("/api/v1/events", name="events").json()]

    @task(5)
    def read_event_teams(self):
        if self.event_ids:
            event_id = self.event_ids[0]
            self.client.get(f"/api/v1/events/{event_id}/teams", name="event teams")

    @task(2)
    def read_evaluator_dashboard(self):
        self.client.get("/api/v1/evaluator/dashboard", name="evaluator dashboard")

    @task(1)
    def read_own_evaluations(self):
        if self.event_ids:
            self.client.get(
                f"/api/v1/events/{self.event_ids[0]}/my-evaluations",
                name="my evaluations",
            )

    def evaluation_headers(self):
        return {"X-CSRF-Token": self.csrf, "Idempotency-Key": str(uuid.uuid4())}
