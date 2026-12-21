"""恢复期间统一排空；超时不得关闭数据库或替换文件。"""

import asyncio
from collections.abc import Sequence

from .request_gate import RequestGate
from .runtime import Runtime


async def drain_services(
    runtime: Runtime,
    gate: RequestGate,
    workers: Sequence[asyncio.Task[None]],
    chat_jobs: dict[str, asyncio.Task[None]],
    *,
    timeout: float = 120.0,
) -> None:
    """调用者持有恢复锁；失败时保持维护，由上层决定恢复服务。"""
    runtime.enter_maintenance("DATABASE_RESTORE")
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    await gate.drain(max(0.0, deadline - loop.time()))
    # 请求排空后不会再由 HTTP 请求创建新的对话任务。
    pending = set(workers) | set(chat_jobs.values())
    if pending:
        done, unfinished = await asyncio.wait(
            pending, timeout=max(0.0, deadline - loop.time())
        )
        if unfinished:
            raise TimeoutError("Database users did not drain")
        for task in done:
            if task.cancelled():
                raise RuntimeError("Database worker cancelled during drain")
            task.result()
    if chat_jobs:
        raise RuntimeError("Chat jobs remain registered after drain")
