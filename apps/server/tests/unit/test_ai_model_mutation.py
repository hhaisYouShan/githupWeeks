"""Cancellation must not interrupt a model credential mutation."""

import asyncio

import pytest

from github_weekly.modules.settings.model_service import _finish_mutation


@pytest.mark.parametrize("fail", [False, True])
async def test_cancelled_caller_waits_for_mutation(fail):
    started = asyncio.Event()
    release = asyncio.Event()
    finished = asyncio.Event()

    async def mutation():
        started.set()
        try:
            await release.wait()
            if fail:
                raise RuntimeError("simulated storage failure")
            return 42
        finally:
            finished.set()

    caller = asyncio.create_task(_finish_mutation(mutation()))
    try:
        await asyncio.wait_for(started.wait(), timeout=2)
        caller.cancel()
        await asyncio.sleep(0)
        assert not caller.done()
        caller.cancel()
        await asyncio.sleep(0)
        assert not caller.done()
    finally:
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(caller, timeout=2)
    assert finished.is_set()


async def test_mutation_preserves_result_and_failure():
    async def success():
        return 42

    async def failure():
        raise RuntimeError("simulated storage failure")

    assert await _finish_mutation(success()) == 42
    with pytest.raises(RuntimeError, match="simulated storage failure"):
        await _finish_mutation(failure())
