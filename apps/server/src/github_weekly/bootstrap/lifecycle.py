"""恢复期间统一排空；超时不得关闭数据库或替换文件。"""

import asyncio
from collections.abc import Callable, Sequence

from .request_gate import RequestGate
from .runtime import Runtime


async def drain_services(
    runtime: Runtime,
    gate: RequestGate,
    workers: Sequence[asyncio.Task[None]],
    chat_jobs: dict[str, asyncio.Task[None]],
    *,
    timeout: float = 120.0,
    close_chat_admission: Callable[[], None] | None = None,
) -> None:
    """停止新业务并等待所有数据库使用者安全结束。

    调用者必须持有恢复锁。
    排空失败时保持维护状态，不得替换数据库。
    """
    runtime.enter_maintenance("DATABASE_RESTORE")

    if close_chat_admission is not None:
        close_chat_admission()

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    await gate.drain(
        max(0.0, deadline - loop.time())
    )

    pending = set(workers) | set(chat_jobs.values())

    if pending:
        done, unfinished = await asyncio.wait(
            pending,
            timeout=max(0.0, deadline - loop.time()),
        )

        if unfinished:
            raise TimeoutError(
                "Database users did not drain"
            )

        for task in done:
            if task.cancelled():
                raise RuntimeError(
                    "Database worker cancelled during drain"
                )
            task.result()

    if chat_jobs:
        raise RuntimeError(
            "Chat jobs remain registered after drain"
        )
