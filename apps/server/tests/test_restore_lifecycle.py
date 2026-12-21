import asyncio

import pytest

from github_weekly.bootstrap.lifecycle import drain_services
from github_weekly.bootstrap.request_gate import RequestGate
from github_weekly.bootstrap.runtime import Runtime


@pytest.mark.asyncio
async def test_restore_drains_active_requests():
    runtime = Runtime()
    runtime.ready = True
    gate = RequestGate()
    gate.enter()

    async def finish_request():
        await asyncio.sleep(0.01)
        gate.leave()

    request = asyncio.create_task(finish_request())

    try:
        await drain_services(
            runtime,
            gate,
            [],
            {},
            timeout=1.0,
        )
        assert gate.active == 0
        assert runtime.ready is False
        assert runtime.maintenance_reason == "DATABASE_RESTORE"
    finally:
        await request


@pytest.mark.asyncio
async def test_restore_closes_chat_admission():
    runtime = Runtime()
    runtime.ready = True
    gate = RequestGate()
    closed = False

    def close_admission():
        nonlocal closed
        closed = True

    await drain_services(
        runtime,
        gate,
        [],
        {},
        close_chat_admission=close_admission,
    )

    assert closed is True
    assert runtime.ready is False


@pytest.mark.asyncio
async def test_restore_timeout_preserves_maintenance():
    runtime = Runtime()
    runtime.ready = True
    gate = RequestGate()
    gate.enter()

    try:
        with pytest.raises(TimeoutError):
            await drain_services(
                runtime,
                gate,
                [],
                {},
                timeout=0.01,
            )

        assert runtime.ready is False
        assert runtime.maintenance_reason == "DATABASE_RESTORE"
        assert gate.active == 1
    finally:
        gate.leave()


@pytest.mark.asyncio
async def test_restore_waits_for_workers():
    runtime = Runtime()
    runtime.ready = True
    gate = RequestGate()

    async def worker():
        while runtime.ready:
            await asyncio.sleep(0.001)

    task = asyncio.create_task(worker())

    try:
        await drain_services(
            runtime,
            gate,
            [task],
            {},
            timeout=1.0,
        )
        assert task.done()
        assert not task.cancelled()
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(
            task,
            return_exceptions=True,
        )


@pytest.mark.asyncio
async def test_restore_worker_failure_preserves_maintenance():
    runtime = Runtime()
    runtime.ready = True
    gate = RequestGate()

    async def worker():
        raise RuntimeError("worker failed")

    task = asyncio.create_task(worker())

    with pytest.raises(RuntimeError, match="worker failed"):
        await drain_services(
            runtime,
            gate,
            [task],
            {},
            timeout=1.0,
        )

    assert runtime.ready is False
    assert runtime.maintenance_reason == "DATABASE_RESTORE"
