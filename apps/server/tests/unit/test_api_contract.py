"""API 契约、数据管理及业务接口回归测试。"""

from pathlib import Path

from fastapi.testclient import TestClient

from github_weekly.bootstrap.config import Settings
from github_weekly.main import create_app


def test_openapi_contract() -> None:
    schema = create_app().openapi()
    paths = schema["paths"]

    http_methods = {
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
        "trace",
    }

    operations = {
        (path, method): operation
        for path, methods in paths.items()
        if path.startswith("/api/v1/")
        for method, operation in methods.items()
        if method in http_methods
    }

    # F10 简化后，原有 61 个操作移除 10 个，
    # 新增数据库信息、备份导出、备份恢复 3 个操作。
    # 后续新增项目备注 4 个操作及 README 翻译。
    assert len(operations) == 60, sorted(operations)

    operation_ids = [
        operation["operationId"]
        for operation in operations.values()
    ]

    assert all(operation_ids)
    assert len(set(operation_ids)) == len(operation_ids)

    for operation_id in (
        "translate_readme",
        "save_readme_translation",
        "list_repository_notes",
        "create_repository_note",
        "update_repository_note",
        "delete_repository_note",
    ):
        assert operation_id in operation_ids, operation_id

    assert operations[
        ("/api/v1/collection/live-preview", "get")
    ]["operationId"] == "live_trending_preview"

    assert (
        "text/event-stream"
        in operations[
            ("/api/v1/events", "get")
        ]["responses"]["200"]["content"]
    )

    expected_data_operations = {
        ("/api/v1/system/database", "get"): "database_info",
        ("/api/v1/backup/export", "get"): "export_backup",
        ("/api/v1/backup/restore", "post"): "restore_backup",
    }

    for key, operation_id in expected_data_operations.items():
        assert key in operations, key
        assert operations[key]["operationId"] == operation_id
        assert "200" in operations[key]["responses"]

    retired_prefixes = (
        "/api/v1/backups",
        "/api/v1/restores",
        "/api/v1/data/info",
    )

    for path in paths:
        assert not any(
            path == prefix or path.startswith(prefix + "/")
            for prefix in retired_prefixes
        ), path


def test_retired_data_endpoints_return_404(
    tmp_path: Path,
) -> None:
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        retired_endpoints = (
            ("GET", "/api/v1/data/info"),
            ("GET", "/api/v1/backups"),
            ("POST", "/api/v1/backups"),
            (
                "GET",
                "/api/v1/backups/"
                "00000000-0000-0000-0000-000000000001/download",
            ),
            ("POST", "/api/v1/restores"),
            ("POST", "/api/v1/restores/preview"),
        )

        for method, path in retired_endpoints:
            response = client.request(method, path)

            assert response.status_code == 404, (
                method,
                path,
                response.status_code,
                response.text,
            )


def test_database_info_contract(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        response = client.get("/api/v1/system/database")

        assert response.status_code == 200, response.text

        payload = response.json()
        data = payload["data"]

        assert "data_epoch" in payload
        assert payload["data_epoch"] is not None

        assert isinstance(data["schema_version"], str)
        assert data["schema_version"]

        assert type(data["size_bytes"]) is int
        assert data["size_bytes"] > 0

        for field in (
            "snapshot_count",
            "repository_count",
            "favorite_count",
            "session_count",
        ):
            assert type(data[field]) is int
            assert data[field] == 0


def test_backup_restore_requires_confirmation(
    tmp_path: Path,
) -> None:
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        before = client.get("/api/v1/system/status")
        assert before.status_code == 200

        original_epoch = before.json()["data"]["data_epoch"]

        exported = client.get("/api/v1/backup/export")
        assert exported.status_code == 200

        response = client.post(
            "/api/v1/backup/restore",
            files={
                "file": (
                    "backup.zip",
                    exported.content,
                    "application/zip",
                ),
            },
            data={"confirm": "false"},
        )

        assert response.status_code == 422, response.text

        error = response.json()["error"]

        assert error["code"] == "VALIDATION_ERROR"
        assert error["message"] == "必须确认覆盖当前数据库"

        after = client.get("/api/v1/system/status")

        assert after.status_code == 200
        assert after.json()["data"]["data_epoch"] == original_epoch
        assert after.json()["data"]["maintenance_mode"] is False
        assert after.json()["data"]["ready"] is True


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
    paths = schema["paths"]

    events = paths["/api/v1/events"]["get"]

    assert set(
        events["responses"]["200"]["content"]
    ) == {"text/event-stream"}

    assert "EventData" in schema["components"]["schemas"]

    assert events["x-sse-data-schema"] == {
        "$ref": "#/components/schemas/EventData"
    }

    export = paths["/api/v1/backup/export"]["get"]

    assert export["operationId"] == "export_backup"

    export_content = export["responses"]["200"]["content"]

    assert "application/zip" in export_content

    binary_schema = export_content["application/zip"]["schema"]

    assert binary_schema["type"] == "string"
    assert binary_schema["format"] == "binary"

    assert schema["x-error-codes"]["NOT_IMPLEMENTED"] == 501


def test_restore_multipart_contract() -> None:
    schema = create_app().openapi()

    operation = schema["paths"][
        "/api/v1/backup/restore"
    ]["post"]

    assert operation["operationId"] == "restore_backup"
    assert "200" in operation["responses"]
    assert "422" in operation["responses"]

    request_body = operation["requestBody"]

    assert request_body["required"] is True
    assert "multipart/form-data" in request_body["content"]

    body_schema = request_body["content"][
        "multipart/form-data"
    ]["schema"]

    if "$ref" in body_schema:
        reference = body_schema["$ref"]

        assert reference.startswith("#/components/schemas/")

        schema_name = reference.rsplit("/", 1)[-1]

        body_schema = schema["components"]["schemas"][
            schema_name
        ]

    properties = body_schema["properties"]
    required = set(body_schema["required"])

    assert set(properties) == {"file", "confirm"}
    assert required == {"file", "confirm"}

    assert properties["file"]["type"] == "string"
    assert (
        properties["file"].get("format") == "binary"
        or properties["file"].get("contentMediaType")
        == "application/octet-stream"
    )

    assert properties["confirm"]["type"] == "boolean"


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
