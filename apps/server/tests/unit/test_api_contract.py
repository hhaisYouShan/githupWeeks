"""契约覆盖及占位错误测试。"""

from fastapi.testclient import TestClient
from github_weekly.main import create_app


def test_openapi_contract() -> None:
    schema = create_app().openapi()
    operations = [op for path, methods in schema["paths"].items() if path.startswith("/api/v1/") for op in methods.values()]
    assert len(operations) == 60
    assert len({op["operationId"] for op in operations}) == 60
    assert "text/event-stream" in schema["paths"]["/api/v1/events"]["get"]["responses"]["200"]["content"]


def test_placeholder_is_not_success() -> None:
    client = TestClient(create_app(), base_url="http://localhost")
    response = client.get("/api/v1/weekly")
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"


def test_invalid_page() -> None:
    client = TestClient(create_app(), base_url="http://localhost")
    assert client.get("/api/v1/favorites?page=0").status_code == 422
