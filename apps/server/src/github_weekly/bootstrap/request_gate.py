"""恢复门禁：跟踪完整 ASGI 生命周期，包括流式响应和后台清理。"""

import asyncio

from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from github_weekly.api.errors import error_response


class RequestGate:
    def __init__(self) -> None:
        self.active = 0
        self.drained = asyncio.Event()
        self.drained.set()
        self.restore_lock = asyncio.Lock()

    def enter(self) -> None:
        self.active += 1
        self.drained.clear()

    def leave(self) -> None:
        self.active -= 1
        if self.active == 0:
            self.drained.set()

    async def drain(self, timeout: float) -> None:
        await asyncio.wait_for(self.drained.wait(), timeout)


class RestoreGateMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        if not path.startswith("/api/") or path in {
            "/api/system/health", "/api/v1/system/status"
        }:
            await self.app(scope, receive, send)
            return
        state = scope["app"].state
        gate: RequestGate = state.request_gate
        if state.runtime.maintenance_reason:
            response = error_response(Request(scope), 503, "MAINTENANCE", "系统维护中")
            await response(scope, receive, send)
            return
        # 恢复请求本身不计入排空；恢复编排必须独占 restore_lock，
        # 并在等待 drain 之前同步进入维护状态。
        if path == "/api/v1/backup/restore" and scope["method"] == "POST":
            await self.app(scope, receive, send)
            return
        gate.enter()
        try:
            await self.app(scope, receive, send)
        finally:
            gate.leave()
