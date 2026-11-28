"""Run a staged evaluator workload using only asyncio and the project's httpx dependency.

Credentials must be synthetic, unique evaluator accounts in an isolated event. Each account
needs an active event membership; the event must be active with evaluations open.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx


def percentile(values: list[float], percent: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) - 1) * percent)))
    return round(ordered[index], 2)


def score_for(criterion: dict) -> str:
    maximum = Decimal(str(criterion["max_score"]))
    precision = int(criterion["decimal_places"])
    quantum = Decimal(1).scaleb(-precision)
    return str(min(Decimal("1"), maximum).quantize(quantum))


async def run(args: argparse.Namespace) -> int:
    base_url = os.environ.get("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    event_id = os.environ["EVENT_ID"]
    team_id = os.environ["TEAM_ID"]
    credentials_path = Path(os.environ["LOAD_USERS_FILE"])
    credentials = json.loads(credentials_path.read_text(encoding="utf-8"))
    if not isinstance(credentials, list) or args.users < 1 or args.users > len(credentials):
        raise SystemExit("--users must be between 1 and the number of credentials in LOAD_USERS_FILE")

    timings: dict[str, list[float]] = defaultdict(list)
    failures: list[str] = []
    semaphore = asyncio.Semaphore(args.users)
    started = time.perf_counter()

    async def request(client: httpx.AsyncClient, metric: str, method: str, path: str, **kwargs):
        before = time.perf_counter()
        try:
            response = await client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            failures.append(f"{metric}: network error ({type(exc).__name__})")
            return None
        timings[metric].append((time.perf_counter() - before) * 1000)
        if response.status_code >= 400:
            failures.append(f"{metric}: HTTP {response.status_code}")
        return response

    async def evaluator(index: int, credential: dict):
        if args.ramp_seconds:
            await asyncio.sleep(args.ramp_seconds * index / args.users)
        async with semaphore, httpx.AsyncClient(base_url=base_url, timeout=30.0) as client:
            login = await request(
                client,
                "login",
                "POST",
                "/api/v1/auth/login",
                json={"identifier": credential["identifier"], "password": credential["password"]},
            )
            if login is None or login.status_code != 200:
                return
            csrf = login.json().get("csrf_token", "")
            headers = {"X-CSRF-Token": csrf}

            await request(client, "teams_read", "GET", f"/api/v1/events/{event_id}/teams")
            criteria_response = await request(
                client, "criteria_read", "GET", f"/api/v1/events/{event_id}/criteria"
            )
            if criteria_response is None or criteria_response.status_code != 200:
                return
            criteria = criteria_response.json()
            scores = [
                {
                    "criterion_id": item["id"],
                    "score": score_for(item),
                    "comment": "Synthetic load-test score",
                }
                for item in criteria
            ]
            body = {"team_id": team_id, "scores": scores}
            save = await request(
                client,
                "draft_save",
                "PUT",
                f"/api/v1/events/{event_id}/teams/{team_id}/my-evaluation",
                headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
                json=body,
            )
            if save is None or save.status_code != 200:
                return
            submit_body = {**body, "expected_revision": save.json()["revision"]}
            await request(
                client,
                "submit",
                "POST",
                f"/api/v1/events/{event_id}/teams/{team_id}/submit",
                headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
                json=submit_body,
            )

    await asyncio.gather(
        *(evaluator(index, item) for index, item in enumerate(credentials[: args.users]))
    )
    duration = time.perf_counter() - started
    total_requests = sum(map(len, timings.values()))
    report = {
        "completed_at": datetime.now(UTC).isoformat(),
        "base_url": base_url,
        "users": args.users,
        "ramp_seconds": args.ramp_seconds,
        "duration_seconds": round(duration, 3),
        "requests": total_requests,
        "requests_per_second": round(total_requests / duration, 2) if duration else 0,
        "failures": failures,
        "metrics_ms": {
            name: {
                "count": len(values),
                "mean": round(statistics.fmean(values), 2),
                "p50": percentile(values, 0.50),
                "p95": percentile(values, 0.95),
                "p99": percentile(values, 0.99),
            }
            for name, values in sorted(timings.items())
        },
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", type=int, default=10, help="unique evaluator accounts to use")
    parser.add_argument("--ramp-seconds", type=float, default=10.0)
    parser.add_argument(
        "--report",
        default=".tools/load-results/async-workload.json",
        help="path for the JSON timing report",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
