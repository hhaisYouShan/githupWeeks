"""DEC-14/32/74/75 北京时间边界、终态与重试预算。"""

from datetime import date

import pytest

from github_weekly.modules.scheduler.policy import (
    finalize, in_window, monday_of, new_period, retry_time, scheduled_at,
)


def test_iso_year_and_deadline() -> None:
    """北京时间跨年周、周五最后一毫秒和周六零点。"""
    day = date(2025, 12, 29)
    start = scheduled_at(day)
    period = new_period(day, start)
    assert period.period_key == "2026-W01"
    assert monday_of(start) == day
    assert not in_window(period, start - 1)
    assert in_window(period, start)
    assert in_window(period, period.deadline_at - 1)
    assert not in_window(period, period.deadline_at)
    finalize(period, "missed", period.deadline_at)
    assert not in_window(period, start)
    with pytest.raises(ValueError):
        finalize(period, "success_normal", start)


def test_budget_and_rate_limit() -> None:
    """重试不越窗，首次手动失败及耗尽后没有自动重试。"""
    day = date(2026, 12, 14)
    now = scheduled_at(day)
    assert retry_time(new_period(day, now, first=True), now, None) is None
    period = new_period(day, now)
    for used, minutes in enumerate([5, 15, 30]):
        period.retry_used = used
        assert retry_time(period, now, None) == now + minutes * 60_000
        assert retry_time(period, now, period.deadline_at - 1) == period.deadline_at - 1
        assert retry_time(period, now, period.deadline_at) is None
    period.retry_used = 3
    assert retry_time(period, now, None) is None
