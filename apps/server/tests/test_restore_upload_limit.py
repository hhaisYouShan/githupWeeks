import pytest
from httpx import ASGITransport, AsyncClient

from github_weekly.bootstrap.config import Settings
from github_weekly.bootstrap.upload_gate import (
    RestoreUploadLimitMiddleware,
)
from github_weekly.main import create_app


def create_limited_app(tmp_path, max_bytes: int):
    """复用正式注册的中间件，仅覆盖测试环境大小限制。"""
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    registered = [
        middleware
        for middleware in app.user_middleware
        if middleware.cls is RestoreUploadLimitMiddleware
    ]

    assert len(registered) == 1

    registered[0].kwargs["max_bytes"] = max_bytes

    return app


@pytest.mark.asyncio
async def test_restore_rejects_oversized_content_length(
    tmp_path,
):
    app = create_limited_app(
        tmp_path,
        max_bytes=128,
    )

    async with app.router.lifespan_context(app):
        epoch = app.state.runtime.data_epoch

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:
            response = await client.post(
                "/api/v1/backup/restore",
                content=b"x" * 256,
            )

            assert response.status_code == 413

            assert response.json()["error"]["code"] == (
                "VALIDATION_ERROR"
            )

            assert app.state.runtime.ready
            assert app.state.runtime.data_epoch == epoch
            assert app.state.runtime.maintenance_reason is None


@pytest.mark.asyncio
async def test_restore_rejects_oversized_stream(
    tmp_path,
):
    app = create_limited_app(
        tmp_path,
        max_bytes=1024,
    )

    boundary = "ghw-test-upload-boundary"

    prefix = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="confirm"\r\n'
        "\r\n"
        "true\r\n"
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; '
        'filename="backup.zip"\r\n'
        "Content-Type: application/zip\r\n"
        "\r\n"
    ).encode("ascii")

    suffix = (
        f"\r\n--{boundary}--\r\n"
    ).encode("ascii")

    assert len(prefix) + 512 < 1024
    assert len(prefix) + 1024 > 1024

    async def chunks():
        yield prefix
        yield b"x" * 512
        yield b"x" * 512
        yield b"x" * 512
        yield suffix

    async with app.router.lifespan_context(app):
        epoch = app.state.runtime.data_epoch

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:
            request = client.build_request(
                "POST",
                "/api/v1/backup/restore",
                content=chunks(),
                headers={
                    "Content-Type": (
                        "multipart/form-data; "
                        f"boundary={boundary}"
                    )
                },
            )

            # 确保测试覆盖实际流式计数，
            # 而非 Content-Length 提前拒绝。
            assert "content-length" not in request.headers

            response = await client.send(request)

            assert response.status_code == 413

            assert response.json()["error"]["code"] == (
                "VALIDATION_ERROR"
            )

            assert app.state.runtime.ready
            assert app.state.runtime.data_epoch == epoch
            assert app.state.runtime.maintenance_reason is None
            assert app.state.runtime.active_restore_id is None

            assert not list(
                (tmp_path / "database").glob(
                    "ghw-restore-upload-*"
                )
            )


@pytest.mark.asyncio
async def test_restore_limit_does_not_affect_status(
    tmp_path,
):
    app = create_limited_app(
        tmp_path,
        max_bytes=1,
    )

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:
            response = await client.get(
                "/api/v1/system/status"
            )

            assert response.status_code == 200
            assert response.json()["data"]["ready"]


@pytest.mark.asyncio
async def test_restore_under_limit_reaches_archive_validation(
    tmp_path,
):
    app = create_limited_app(
        tmp_path,
        max_bytes=4096,
    )

    async with app.router.lifespan_context(app):
        epoch = app.state.runtime.data_epoch

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:
            response = await client.post(
                "/api/v1/backup/restore",
                files={
                    "file": (
                        "backup.zip",
                        b"invalid zip archive",
                        "application/zip",
                    )
                },
                data={"confirm": "true"},
            )

            # 未超过上传限制，应进入正常备份校验，
            # 并因 ZIP 内容非法返回 422，而不是 413。
            assert response.status_code == 422

            assert response.json()["error"]["code"] == (
                "VALIDATION_ERROR"
            )

            assert response.json()["error"]["message"] == (
                "备份格式、版本或完整性校验失败"
            )

            assert app.state.runtime.ready
            assert app.state.runtime.data_epoch == epoch
            assert app.state.runtime.maintenance_reason is None
