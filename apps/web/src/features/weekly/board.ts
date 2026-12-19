import type { Weekly, WeeklyQuery } from '../../services/weeklyBoard';

const timeFormat = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium',
});
const numberFormat = new Intl.NumberFormat('zh-CN');

export function beijingTime(ms: number | null) {
  return ms === null ? '—' : timeFormat.format(ms);
}

export function metric(value: number | null, signed = false) {
  return value === null ? '—' : (signed ? '+' : '') + numberFormat.format(value);
}

export function periodStatus(period: NonNullable<Weekly['current_period']>) {
  if (period.status === 'pending' && period.is_first_period) return '首次等待';
  return {
    pending: '待采集', success_normal: '正常采集', success_delayed: '延迟采集',
    exempt: '首次豁免', missed: '漏采',
  }[period.status];
}

export const appearances = {
  all: '全部项目', first: '首次上榜', continuous: '连续上榜', again: '再次上榜',
};
export const sorts = {
  rank: '原始排名', stars_period: '新增 Stars', stars_total: '总 Stars', forks_total: 'Forks',
};

export function weeklyQuery(date: string | undefined, params: URLSearchParams): WeeklyQuery {
  const appearance = params.get('appearance');
  const sort = params.get('sort');
  return {
    period_date: date,
    language: params.get('language') || undefined,
    appearance: appearance === 'first' || appearance === 'continuous' || appearance === 'again'
      ? appearance : 'all',
    sort: sort === 'stars_period' || sort === 'stars_total' || sort === 'forks_total' ? sort : 'rank',
  };
}
