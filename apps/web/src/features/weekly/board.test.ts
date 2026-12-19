import { expect, test } from 'vitest';
import { beijingTime, metric, weeklyQuery } from './board';

test('UTC 时间戳按北京日期展示，未知指标与零分开', () => {
  expect(beijingTime(Date.UTC(2026, 11, 18, 16))).toBe('2026-12-19 00:00:00');
  expect(beijingTime(null)).toBe('—');
  expect(metric(null, true)).toBe('—');
  expect(metric(0)).toBe('0');
  expect(metric(12500, true)).toBe('+12,500');
});

test('默认榜单省略周期，非法筛选和排序回退', () => {
  const params = new URLSearchParams('appearance=invalid&sort=invalid');
  expect(weeklyQuery(undefined, params)).toEqual({ appearance: 'all', sort: 'rank' });
});

test('显式历史周期与筛选、排序一起进入查询', () => {
  const params = new URLSearchParams('appearance=again&language=unknown&sort=stars_period');
  expect(weeklyQuery('2026-12-14', params)).toEqual({
    period_date: '2026-12-14', appearance: 'again', language: 'unknown', sort: 'stars_period',
  });
});
