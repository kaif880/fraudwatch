"""End-to-end API tests. They need real PostgreSQL and Redis.

Set TEST_DATABASE_URL (an empty, disposable database) and TEST_REDIS_URL.
"""
import os

import pytest

if not os.getenv("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

import joblib
from fastapi.testclient import TestClient

from app.config import Settings
from app.features import FEATURES
from app.main import create_app
from ml.synthetic import make_synthetic

PASSWORD = "test-password-123"


@pytest.fixture()
def client(bundle, tmp_path):
    path = tmp_path / "model.joblib"
    joblib.dump(bundle, path)
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        redis_url=os.getenv("TEST_REDIS_URL", "redis://localhost:6379/15"),
        jwt_secret="t" * 40, model_path=str(path),
        admin_username="admin", admin_password=PASSWORD,
        upload_per_minute=100, login_per_minute=8, max_upload_bytes=200_000,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        # Destructive: TEST_DATABASE_URL must point at a throwaway database.
        with app.state.pool.connection() as conn:
            conn.execute("TRUNCATE events RESTART IDENTITY")
            conn.execute("DELETE FROM users WHERE username <> 'admin'")
        app.state.redis.flushdb()
        yield test_client


def login(client, username="admin", password=PASSWORD):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def sample(label=0):
    data = make_synthetic(n=3000, seed=3)
    return data[data["Class"] == label][FEATURES].iloc[0].to_dict()


def test_health_and_auth_required(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/stats").status_code == 401
    assert client.post("/api/events", json={}).status_code == 401


def test_event_is_scored_stored_and_idempotent(client):
    auth = login(client)
    body = {"event_id": "txn-1", "features": sample(1)}
    first = client.post("/api/events", json=body, headers=auth)
    assert first.status_code == 201, first.text
    again = client.post("/api/events", json=body, headers=auth)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    changed = {**body, "features": sample(0)}
    assert client.post("/api/events", json=changed, headers=auth).status_code == 409
    assert len(client.get("/api/events", headers=auth).json()) == 1


def test_invalid_event(client):
    auth = login(client)
    features = {**sample(), "Amount": -5}
    assert client.post("/api/events", json={"features": features}, headers=auth).status_code == 422


def test_csv_upload_stats_and_alert_ack(client):
    auth = login(client)
    data = make_synthetic(n=300, fraud_rate=0.1, seed=9).to_csv(index=False).encode()
    upload = client.post("/api/events/upload", files={"file": ("a.csv", data, "text/csv")}, headers=auth)
    assert upload.status_code == 201, upload.text
    assert upload.json()["inserted"] == 300 and upload.json()["anomalies"] > 0
    stats = client.get("/api/stats?minutes=60", headers=auth).json()
    assert stats["summary"]["total"] == 300
    assert sum(point["total"] for point in stats["timeseries"]) == 300
    assert stats["model"]["synthetic"] is True
    alert = client.get("/api/alerts", headers=auth).json()[0]
    assert client.post(f"/api/alerts/{alert['id']}/ack", headers=auth).status_code == 200
    assert client.post(f"/api/alerts/{alert['id']}/ack", headers=auth).status_code == 404


def test_oversized_upload(client):
    auth = login(client)
    files = {"file": ("big.csv", b"x" * 300_000, "text/csv")}
    assert client.post("/api/events/upload", files=files, headers=auth).status_code == 413


def test_ingestor_cannot_read(client):
    admin = login(client)
    body = {"username": "machine", "password": PASSWORD, "role": "ingestor"}
    assert client.post("/api/auth/users", json=body, headers=admin).status_code == 201
    machine = login(client, "machine")
    assert client.post("/api/events", json={"features": sample()}, headers=machine).status_code == 201
    assert client.get("/api/events", headers=machine).status_code == 403
    assert client.post("/api/auth/users", json=body, headers=machine).status_code == 403


def test_login_rate_limit(client):
    codes = [client.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code
             for _ in range(10)]
    assert codes[0] == 401 and codes[-1] == 429
