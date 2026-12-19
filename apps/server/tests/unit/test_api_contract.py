"""契约覆盖及占位错误测试。"""

from pathlib import Path

from fastapi.testclient import TestClient

from github_weekly.bootstrap.config import Settings
from github_weekly.main import create_app


def test_openapi_contract() -> None:
    schema = create_app().openapi()
    operations = [
        op
        for path, methods in schema["paths"].items()
        if path.startswith("/api/v1/")
        for op in methods.values()
    ]
    assert len(operations) == 61
    assert len({op["operationId"] for op in operations}) == len(operations)
    assert schema["paths"]["/api/v1/collection/live-preview"]["get"]["operationId"] == (
        "live_trending_preview"
    )
    assert (
        "text/event-stream"
        in schema["paths"]["/api/v1/events"]["get"]["responses"]["200"]["content"]
    )


def test_placeholder_is_not_success(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        response = client.get("/api/v1/data/info")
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
    assert set(schema["paths"]["/api/v1/events"]["get"]["responses"]["200"]["content"]) == {
        "text/event-stream"
    }
    assert "EventData" in schema["components"]["schemas"]
    assert (
        "application/zip"
        in schema["paths"]["/api/v1/backups/{backup_id}/download"]["get"]["responses"]["200"][
            "content"
        ]
    )
    assert schema["x-error-codes"]["NOT_IMPLEMENTED"] == 501


def test_collection_management_empty_database(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        overview = client.get("/api/v1/collection/overview")
        assert overview.status_code == 200
        assert overview.json()["data"]["current_period"]["is_first_period"] is True
        assert overview.json()["data"]["last_collection"] is None
        response = client.get(
            "/api/v1/tasks", params={"task_type": "collection", "status": "failed"}
        )
        assert response.status_code == 200
        assert response.json()["data"] == {
            "items": [],
            "total": 0,
            "page": 1,
            "page_size": 20,
            "total_pages": 0,
        }
        assert client.get("/api/v1/tasks?page=0").status_code == 422


def test_task_missing_and_retry_missing(tmp_path: Path) -> None:
    from uuid import uuid4

    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        task_id = uuid4()
        for suffix in ("", "/events", f"/raw/{uuid4()}"):
            response = client.get(f"/api/v1/tasks/{task_id}{suffix}")
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "TASK_NOT_FOUND"
        response = client.post(
            f"/api/v1/tasks/{task_id}/retry", json={"idempotency_key": str(uuid4())}
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "TASK_NOT_FOUND"


def test_empty_search_and_favorites(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        for path in ("/api/v1/search?q=python", "/api/v1/favorites"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.json()["data"]["items"] == []
        assert client.get("/api/v1/search", params={"q": "   "}).status_code == 422
