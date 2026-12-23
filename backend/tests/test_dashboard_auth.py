import base64
from fastapi.testclient import TestClient
from app.core.config import settings
from app.main import app


def _header(user: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_dashboard_requires_login_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "dashboard_username", "emmytrader")
    monkeypatch.setattr(settings, "dashboard_password", "test-only-secret")
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 401
    assert r.headers.get("www-authenticate")
    assert client.get("/api/health").status_code == 401
    assert client.get("/", headers=_header("emmytrader", "wrong")).status_code == 401
    assert client.get("/", headers=_header("emmytrader", "test-only-secret")).status_code == 200
    assert client.get("/api/health", headers=_header("emmytrader", "test-only-secret")).status_code == 200
