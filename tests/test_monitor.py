import asyncio
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app import monitor
from app.main import app
from app.targets import Service


@pytest.fixture
def store(monkeypatch):
    schema = "test_" + uuid4().hex
    with monitor.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema}")
        monitor.initialize()
        yield
    finally:
        with monitor.connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def checks(*values):
    with monitor.connect() as db:
        for code, ms in values:
            monitor.record(db, "gateway", code, ms, "healthy")
    return TestClient(app).get("/api/dashboard").json()


@pytest.mark.parametrize(
    "code,ms,expected",
    [(200, 499, "healthy"), (200, 500, "slow"), (503, 800, "down"), (0, 10, "down")],
)
def test_threshold(code, ms, expected):
    assert monitor.classify(code, ms) == expected


def test_debounce(store):
    assert not checks((503, 10), (200, 50), (503, 10))["incidents"]


def test_incident_and_recovery(store):
    data = checks((503, 20), (503, 30), (503, 40), (200, 40))
    assert len(data["alerts"]) == len(data["incidents"]) == 1
    assert data["incidents"][0]["resolved"] is None
    data = checks((200, 30))
    incident = data["incidents"][0]
    assert incident["resolved"] and incident["failures"] == 3
    assert len(data["alerts"]) == 2 and data["services"][0]["uptime"] == 40
    report = TestClient(app).get(f"/api/incidents/{incident['id']}/report")
    assert "HTTP 503" in report.text and "recovered" in report.text


def test_slow_still_available(store):
    data = checks((200, 550), (200, 900))
    assert data["services"][0]["uptime"] == 100
    assert data["incidents"][0]["peak"] == 900 and data["incidents"][0]["slow"] == 2


def test_timeout():
    def timeout(request):
        raise httpx.ReadTimeout("timeout")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as client:
            return await monitor.probe(client, Service.gateway)

    assert asyncio.run(run())[1] == 0


def test_fixed_targets():
    assert TestClient(app).post("/api/simulate/other/outage").status_code == 422
