import { periodStatus } from '../weekly/board';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { weeklyService } from '../../services/weekly';
import { State } from '../../shared/WeeklyUI';

export default function ArchiveList({
  missed = false,
  compact = false,
}: {
  missed?: boolean;
  compact?: boolean;
}) {
  const result = useQuery({
    queryKey: ['archive', missed],
    queryFn: ({ signal }) => (missed ? weeklyService.missed(signal) : weeklyService.periods(signal)),
  });
  if (result.isPending) return <State kind="loading" title="加载周期中" />;
  if (result.isError)
    return <State kind="error" title={result.error.message} retry={() => void result.refetch()} />;
  if (!result.data.periods.length)
    return <State kind="empty" title={missed ? '暂无漏采记录' : '暂无历史归档'} />;

  const months = new Map<string, typeof result.data.periods>();
  for (const period of result.data.periods) {
    const month = period.period_start_date.slice(0, 7);
    if (!months.has(month)) months.set(month, []);
    months.get(month)!.push(period);
  }
  return (
    <div className="archive">
      {Array.from(months, ([month, periods]) => (
        <details key={month} open>
          <summary>{month.replace('-', ' 年 ')} 月</summary>
          {periods.map((period) => (
            <Link key={period.id} to={'/weekly/' + period.period_start_date}>
              <strong>{period.period_start_date}</strong>
              {!compact && <span className="pill">{missed ? '漏采' : periodStatus(period)}</span>}
              <small>
                {period.project_count == null
                  ? compact
                    ? periodStatus(period)
                    : '无快照'
                  : period.project_count + ' 项'}
              </small>
            </Link>
          ))}
        </details>
      ))}
    </div>
  );
}
