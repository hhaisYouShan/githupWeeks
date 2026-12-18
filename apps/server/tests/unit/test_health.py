"""验证基础存活接口不误报业务就绪。"""

from fastapi.testclient import TestClient

from github_weekly.main import create_app


def test_health() -> None:
    """HTTP 存活且正式业务尚未就绪。"""
    client = TestClient(create_app(), base_url="http://localhost")
    response = client.get("/api/system/health")
    assert response.status_code == 200
    assert response.json() == {"status": "alive", "ready": False}


def test_invalid_host() -> None:
    """拒绝非本地 Host。"""
    client = TestClient(create_app(), base_url="http://external.example")
    assert client.get("/api/system/health").status_code == 400
