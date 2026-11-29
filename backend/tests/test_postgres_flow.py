"""End-to-end authorization and scoring flow; opt in with RUN_DB_INTEGRATION=1."""
import asyncio
import os
from io import BytesIO
from uuid import uuid4

import httpx
import pytest
from openpyxl import load_workbook
from decimal import Decimal
from redis.asyncio import Redis
from sqlalchemy import event as sqlalchemy_event, update
from sqlalchemy.exc import DBAPIError

if os.getenv("RUN_DB_INTEGRATION") != "1":
    pytest.skip("Set RUN_DB_INTEGRATION=1 with an isolated PostgreSQL database", allow_module_level=True)

from app.db import SessionLocal, engine
from app.main import app
from app.models import EvaluationScore, Role, User
from app.security import hash_password


async def sign_in(client, identifier, password):
    response = await client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["csrf_token"]


async def update_password(client, csrf, old):
    response = await client.post("/api/v1/auth/change-password", headers={"X-CSRF-Token": csrf}, json={
        "current_password": old,
        "new_password": "Secure-Integration-Password-2026!",
    })
    assert response.status_code == 200, response.text


async def count_sql(client, path):
    statements = []

    def record_statement(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    sqlalchemy_event.listen(engine.sync_engine, "before_cursor_execute", record_statement)
    try:
        response = await client.get(path)
    finally:
        sqlalchemy_event.remove(engine.sync_engine, "before_cursor_execute", record_statement)
    return response, statements


@pytest.mark.asyncio
async def test_redis_service_connection_and_round_trip():
    client = Redis.from_url(os.environ["APP_REDIS_URL"], decode_responses=True)
    key = f"evalu8:integration:{uuid4().hex}"
    try:
        assert await client.ping() is True
        assert await client.set(key, "ready", ex=30) is True
        assert await client.get(key) == "ready"
    finally:
        await client.delete(key)
        await client.aclose()


@pytest.mark.asyncio
async def test_event_isolation_concurrent_evaluation_and_locking():
    suffix = uuid4().hex[:10]
    admin_email = f"admin-{suffix}@example.com"
    admin_password = "Admin-Integration-Password-2026!"

    async def seed_admin():
        async with SessionLocal() as db:
            db.add(User(role=Role.ADMIN, email=admin_email, display_name="Integration Admin", password_hash=hash_password(admin_password)))
            await db.commit()

    await seed_admin()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as admin_client, \
            httpx.AsyncClient(transport=transport, base_url="http://test") as ev1_client, \
            httpx.AsyncClient(transport=transport, base_url="http://test") as ev2_client:
        admin_csrf = await sign_in(admin_client, admin_email, admin_password)
        csrf_headers = {"X-CSRF-Token": admin_csrf}

        event_res = await admin_client.post("/api/v1/admin/events", headers=csrf_headers, json={"name": f"Event {suffix}", "description": "Integration event"})
        assert event_res.status_code == 201, event_res.text
        event_id = event_res.json()["id"]
        team_res = await admin_client.post(f"/api/v1/admin/events/{event_id}/teams", headers=csrf_headers, json={
            "team_code": f"T-{suffix}", "name": "=1+1", "project_title": "Accessible Transit", "members": ["A", "B"],
        })
        assert team_res.status_code == 201, team_res.text
        team_id = team_res.json()["id"]
        for idx in range(1, 30):
            extra_team = await admin_client.post(f"/api/v1/admin/events/{event_id}/teams", headers=csrf_headers, json={
                "team_code": f"T-{suffix}-{idx:02d}", "name": f"Synthetic Team {idx:02d}",
                "project_title": "Performance query-count fixture",
            })
            assert extra_team.status_code == 201, extra_team.text

        criteria_res = await admin_client.post(f"/api/v1/admin/events/{event_id}/criteria-versions", headers=csrf_headers, json={
            "criteria": [{"key": "impact", "name": "Impact", "description": "Useful impact", "max_score": "10", "decimal_places": 1, "required": True, "enabled": True, "display_order": 0}],
        })
        assert criteria_res.status_code == 201, criteria_res.text
        version_id = criteria_res.json()["id"]
        published = await admin_client.post(f"/api/v1/admin/events/{event_id}/criteria-versions/{version_id}/publish", headers=csrf_headers)
        assert published.status_code == 200, published.text
        criterion_id = (await admin_client.get(f"/api/v1/events/{event_id}/criteria")).json()[0]["id"]
        assert (await admin_client.post(f"/api/v1/admin/events/{event_id}/activate", headers=csrf_headers)).status_code == 200
        assert (await admin_client.post(f"/api/v1/admin/events/{event_id}/open-evaluations", headers=csrf_headers)).status_code == 200

        credentials = []
        for idx in (1, 2):
            response = await admin_client.post("/api/v1/admin/evaluators", headers=csrf_headers, json={
                    "email": f"judge{idx}-{suffix}@example.com", "display_name": f"Judge {idx} {suffix}", "event_ids": [event_id],
            })
            assert response.status_code == 201, response.text
            credentials.append(response.json())

        clients = [ev1_client, ev2_client]
        tokens = []
        for client, credential in zip(clients, credentials):
            csrf = await sign_in(client, credential["evaluator_code"], credential["temporary_passphrase"])
            await update_password(client, csrf, credential["temporary_passphrase"])
            tokens.append((await client.get("/api/v1/auth/csrf")).json()["csrf_token"])

        for client in clients:
            teams = (await client.get(f"/api/v1/events/{event_id}/teams")).json()
            assert len(teams) == 30 and team_id in [team["id"] for team in teams]
        assert (await ev1_client.get(f"/api/v1/admin/events/{event_id}/leaderboard")).status_code == 403

        async def submit(client, csrf, score, idem):
            payload = {"team_id": team_id, "scores": [{"criterion_id": criterion_id, "score": str(score), "comment": "private"}]}
            return await client.post(f"/api/v1/events/{event_id}/teams/{team_id}/submit", headers={"X-CSRF-Token": csrf, "Idempotency-Key": idem}, json=payload)

        responses = await asyncio.gather(*(submit(clients[i], tokens[i], score, f"submit-{suffix}-{i}") for i, score in enumerate(("8.0", "6.0"))))
        assert [response.status_code for response in responses] == [200, 200], [r.text for r in responses]
        assert all(response.json()["state"] == "SUBMITTED" for response in responses)

        duplicate = await submit(ev1_client, tokens[0], "8.0", f"submit-{suffix}-0")
        assert duplicate.status_code == 200
        conflict = await submit(ev1_client, tokens[0], "7.0", f"submit-{suffix}-0")
        assert conflict.status_code == 409
        my_response, my_sql = await count_sql(ev1_client, f"/api/v1/events/{event_id}/my-evaluations")
        assert my_response.status_code == 200, my_response.text
        my_data = my_response.json()
        assert len(my_data) == 1
        assert my_data[0]["total"] == "8.0000"
        assert len(my_sql) <= 5, f"Evaluator history used {len(my_sql)} statements for one record"
        other_evaluator_data = (await ev2_client.get(f"/api/v1/events/{event_id}/my-evaluations")).json()
        assert len(other_evaluator_data) == 1
        assert other_evaluator_data[0]["total"] == "6.0000"

        leaderboard, leaderboard_sql = await count_sql(admin_client, f"/api/v1/admin/events/{event_id}/leaderboard")
        assert leaderboard.status_code == 200, leaderboard.text
        assert leaderboard.json()["items"][0]["average_score"] == "7.0000"
        assert len(leaderboard_sql) <= 5, f"Leaderboard used {len(leaderboard_sql)} statements for 30 teams"
        result_data, result_sql = await count_sql(admin_client, f"/api/v1/admin/events/{event_id}/results")
        assert result_data.status_code == 200, result_data.text
        assert len(result_data.json()["items"][0]["evaluations"]) == 2
        assert len(result_sql) <= 7, f"Results used {len(result_sql)} statements for 30 teams"
        export = await admin_client.post(f"/api/v1/admin/events/{event_id}/export", headers=csrf_headers)
        assert export.status_code == 200
        workbook = load_workbook(BytesIO(export.content), data_only=False)
        leaderboard_sheet = workbook["Leaderboard"]
        assert leaderboard_sheet["A2"].value == 1
        assert leaderboard_sheet["C2"].value == "'=1+1"
        assert leaderboard_sheet["C2"].data_type != "f"
        assert workbook["Evaluator scores"].max_row == 3
        workbook.close()

        async with SessionLocal() as db:
            with pytest.raises(DBAPIError, match="score outside criterion bounds"):
                await db.execute(update(EvaluationScore).where(EvaluationScore.evaluation_id == my_data[0]["id"]).values(score=Decimal("10.1")))
                await db.commit()
            await db.rollback()

        invalidated = await admin_client.post(f"/api/v1/admin/evaluations/{my_data[0]['id']}/invalidate", headers={"X-CSRF-Token": admin_csrf}, json={"reason": "Duplicate score discovered during review"})
        assert invalidated.status_code == 200, invalidated.text
        assert invalidated.json()["state"] == "INVALIDATED"
        assert (await submit(ev1_client, tokens[0], "8.0", f"after-invalidation-{suffix}")).status_code == 409
        pending = await admin_client.get(f"/api/v1/admin/events/{event_id}/evaluators/{credentials[0]['id']}/pending")
        assert pending.status_code == 200 and pending.json()[0]["evaluation_state"] == "INVALIDATED"
        revised_board = await admin_client.get(f"/api/v1/admin/events/{event_id}/leaderboard")
        assert revised_board.json()["items"][0]["evaluation_count"] == 1
        assert revised_board.json()["items"][0]["average_score"] == "6.0000"

        lock = await admin_client.post(f"/api/v1/admin/events/{event_id}/lock", headers={"X-CSRF-Token": admin_csrf})
        assert lock.status_code == 200
        blocked = await submit(ev1_client, tokens[0], "9.0", f"locked-{suffix}")
        assert blocked.status_code == 409
        async with SessionLocal() as db:
            with pytest.raises(DBAPIError, match="evaluation writes are closed"):
                await db.execute(update(EvaluationScore).where(EvaluationScore.evaluation_id == my_data[0]["id"]).values(score=Decimal("8.5")))
                await db.commit()
            await db.rollback()
