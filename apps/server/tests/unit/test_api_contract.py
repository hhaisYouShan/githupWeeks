"""契约覆盖及占位错误测试。"""

from pathlib import Path

from github_weekly.bootstrap.config import Settings
from fastapi.testclient import TestClient
from github_weekly.main import create_app


def test_openapi_contract() -> None:
    schema = create_app().openapi()
    operations = [op for path, methods in schema["paths"].items() if path.startswith("/api/v1/") for op in methods.values()]
    assert len(operations) == 60
    assert len({op["operationId"] for op in operations}) == 60
    assert "text/event-stream" in schema["paths"]["/api/v1/events"]["get"]["responses"]["200"]["content"]


def test_placeholder_is_not_success(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        response = client.get("/api/v1/search", params={"q": "python"})
        assert response.status_code == 501
        assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"


def test_weekly_requires_readiness(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path))
    client = TestClient(app, base_url="http://localhost")
    for path in ("/weekly", "/periods", "/periods/missed"):
        response = client.get("/api/v1" + path)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "MAINTENANCE"


def test_weekly_initialized_empty_database(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        response = client.get("/api/v1/weekly")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["current_period"]["is_first_period"] is True
        assert data["snapshot"] is None
        assert data["items"] == []
        assert data["counts"]["all"] == 0


def test_invalid_page() -> None:
    client = TestClient(create_app(), base_url="http://localhost")
    assert client.get("/api/v1/favorites?page=0").status_code == 422


def test_binary_and_event_contract() -> None:
    schema = create_app().openapi()
    assert set(schema["paths"]["/api/v1/events"]["get"]["responses"]["200"]["content"]) == {"text/event-stream"}
    assert "EventData" in schema["components"]["schemas"]
    assert "application/zip" in schema["paths"]["/api/v1/backups/{backup_id}/download"]["get"]["responses"]["200"]["content"]
    assert schema["x-error-codes"]["NOT_IMPLEMENTED"] == 501
