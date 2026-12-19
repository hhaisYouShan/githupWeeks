import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, State } from '../../shared/WeeklyUI';
import { requestError, weeklyBoard, type Weekly } from '../../services/weeklyBoard';
import { appearances, beijingTime, metric, periodStatus, sorts, weeklyQuery } from './board';
import styles from './WeeklyPage.module.css';

function RepositoryCard({ item }: { item: Weekly['items'][number] }) {
  const [failed, setFailed] = useState(false);
  const { metrics, introduction, appearance_status: appearance } = item;
  return <article>
    <small>#{metrics.rank ?? '—'} · {item.language ?? '未知语言'}
      {appearance && <span title="按有效榜单统计，跳过漏采周期"> · {appearances[appearance]}
        {appearance === 'continuous' && ' ' + item.consecutive_count + ' 周'}</span>}
      {item.availability === 'deleted' && ' · 已不可用'}
    </small>
    <h2>
      {!failed && item.avatar_url?.startsWith('https://avatars.githubusercontent.com/')
        ? <img className={styles.logo} alt="" src={item.avatar_url} onError={() => setFailed(true)} />
        : <span className={styles.logo} aria-hidden="true">{item.owner.slice(0, 1).toUpperCase()}</span>}
      {item.url.startsWith('https://github.com/')
        ? <a href={item.url} target="_blank" rel="noopener noreferrer">{item.full_name}</a>
        : item.full_name}
    </h2>
    <p>{introduction.content || item.description || '暂无介绍'}</p>
    Stars {metric(metrics.stars_total)} · 本周新增 {metric(metrics.stars_period, true)} · Forks {metric(metrics.forks_total)}
  </article>;
}

export function WeeklyResults({ date, periods, revision }: {
  date?: string; periods: NonNullable<Weekly['display_period']>[]; revision: string;
}) {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const query = weeklyQuery(date, params);
  const result = useQuery({
    queryKey: ['weekly', revision, query],
    queryFn: ({ signal }) => weeklyBoard.list(query, signal),
  });
  function handleFilter(name: string, value: string) {
    setParams(old => {
      const next = new URLSearchParams(old);
      if (value) next.set(name, value);
      else next.delete(name);
      return next;
    });
  }
  const board = result.data?.data;
  const period = board?.display_period;
  const snapshot = board?.snapshot;
  if (result.isPending) return <State kind="loading" title="正在加载榜单" />;
  return <>
    {result.isError && <State kind="error" title={'榜单加载失败 · ' + requestError(result.error)}
      retry={() => void result.refetch()}>
      {board && <p>以下为上次读取的数据，可能已过期。读取时间 {beijingTime(result.dataUpdatedAt)}</p>}
      {date && <Link to="/">返回最近成功榜单</Link>}
    </State>}
    {board && <>
      <div className={styles.controls}>
        <Button disabled={!board.previous_date} onClick={() => navigate('/weekly/' + board.previous_date)}>上一周</Button>
        {period && <select aria-label="选择周期" value={period.period_start_date}
          onChange={event => navigate('/weekly/' + event.target.value)}>
          {(periods.length ? periods : [period]).map(p =>
            <option key={p.id} value={p.period_start_date}>{p.period_start_date} · {periodStatus(p)}</option>)}
        </select>}
        <Button disabled={!board.next_date} onClick={() => navigate('/weekly/' + board.next_date)}>下一周</Button>
        {date && <Link to="/">最近成功榜单</Link>}
      </div>
      {!snapshot ? <State kind="empty" title={period?.status === 'missed'
        ? '本期漏采，无法补采历史榜单' : '尚未采集'} /> : <>
        <p>展示榜单 {period?.period_start_date} · {snapshot.collection_type === 'normal' ? '正常采集' : '延迟采集'}
          {' · 采集时间 '}{beijingTime(snapshot.captured_at)}（北京时间）· 共 {snapshot.project_count} 个项目</p>
        <div className={styles.controls}>
          <select aria-label="上榜状态" value={query.appearance} onChange={e => handleFilter('appearance', e.target.value)}>
            {Object.entries(appearances).map(([value, name]) =>
              <option key={value} value={value}>{name}（{Object.entries(board.counts).find(([key]) => key === value)?.[1]}）</option>)}
          </select>
          <select aria-label="语言" value={query.language ?? ''} onChange={e => handleFilter('language', e.target.value)}>
            <option value="">全部语言</option>
            {board.languages.map(({ language, count }) =>
              <option key={language ?? 'unknown'} value={language ?? 'unknown'}>{language ?? '未知语言'}（{count}）</option>)}
          </select>
          <select aria-label="排序" value={query.sort} onChange={e => handleFilter('sort', e.target.value)}>
            {Object.entries(sorts).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
          <Button disabled={!params.size} onClick={() => setParams({})}>清除筛选</Button>
        </div>
        {board.items.length ? board.items.map(item => <RepositoryCard key={item.id} item={item} />)
          : <State kind="empty" title="没有符合筛选条件的项目" />}
      </>}
    </>}
  </>;
}
