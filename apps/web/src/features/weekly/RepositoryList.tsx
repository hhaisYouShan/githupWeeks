import { useEffect, useState } from 'react';
import { Icon } from '../../shared/Icon';
import { LivePreview } from './LivePreview';
import { beijingTime, periodStatus } from './board';
import { CurrentCollectionSection } from './CurrentCollectionSection';
import ProjectIntroduction from '../project/ProjectIntroduction';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useParams, useSearchParams, useNavigate, useLocation } from 'react-router-dom';
import { Button, State, Pagination, RepositoryAvatar } from '../../shared/WeeklyUI';
import { captureDataEpoch } from '../../services/http';
import { weeklyService, type WeeklyFilters, type SearchFilters, type FavoriteFilters } from '../../services/weekly';
import type { Repository, Weekly, Match } from '../../services/contracts';

const appearances = [
  ['all', '全部项目'],
  ['first', '首次上榜'],
  ['continuous', '连续上榜'],
  ['again', '再次上榜'],
] as const;
const sorts = [
  ['rank', '默认排名'],
  ['stars_total', '总 Stars'],
  ['stars_period', '本周 Stars'],
  ['forks_total', 'Forks'],
] as const;

export default function RepositoryList({ mode }: { mode: 'weekly' | 'search' | 'favorites' }) {
  const { date } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const q = (params.get('q') ?? '').trim();
  const requestedPage = Number(params.get('page') ?? '1');
  const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const client = useQueryClient();
  const appearance = appearances.find(([v]) => v === params.get('appearance'))?.[0] ?? 'all';
  const sort = sorts.find(([v]) => v === params.get('sort'))?.[0] ?? 'rank';
  const searchSort = (['relevance','last_seen','appearance_count','stars_total','stars_period','rank'] as const).find(v => v === params.get('sort')) ?? 'relevance';
  const favoriteSort = params.get('sort') === 'stars_total' ? 'stars_total' : 'favorited_at';
  const direction = params.get('direction') === 'asc' ? 'asc' : 'desc';
  const [draft, setDraft] = useState(q);
  useEffect(() => setDraft(q), [q]);
  const language = params.get('language') ?? '';
  const filters: WeeklyFilters = { appearance, sort, language: language || undefined };
  const searchFilters: SearchFilters = { language: language || undefined, sort: searchSort, direction };
  const favoriteFilters: FavoriteFilters = { q: q || undefined, language: language || undefined, sort: favoriteSort };
  function change(key: string, value: string) {
    setParams((old) => {
      const next = new URLSearchParams(old);
      if (value) next.set(key, value);
      else next.delete(key);
      next.delete('page');
      return next;
    });
  }
  const result = useQuery({
    queryKey: ['repositories', mode, date, q, page, appearance, sort, language, searchSort, favoriteSort, direction],
    enabled: mode !== 'search' || q.length > 0,
    queryFn: async ({
      signal,
    }): Promise<{ items: Repository[]; total: number; page: number; weekly: Weekly | null; total_pages?: number; page_size?: number; matches?: Record<string, Match[]> }> => {
      if (mode === 'weekly') {
        const x = await weeklyService.weekly(date, signal, filters);
        return { items: x.items, total: x.items.length, page: 1, weekly: x };
      }
      if (mode === 'search') {
        const x = await weeklyService.search(q, page, signal, searchFilters);
        return { ...x, items: x.items.map((i) => i.repository), weekly: null,
          matches: Object.fromEntries(x.items.map((i) => [i.repository.id, i.matches])) };
      }
      return { ...(await weeklyService.favorites(page, signal, favoriteFilters)), weekly: null };
    },
    refetchInterval: ({ state: { data } }) =>
      data?.items.some((r) => r.introduction.active_task_id) ? 3000 : false,
  });
  const archive = useQuery({
    queryKey: ['archive', false],
    enabled: mode === 'weekly',
    queryFn: ({ signal }) => weeklyService.periods(signal),
  });
  const mutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => weeklyService.favorite(id, enabled),
    onMutate: () => captureDataEpoch(),
    onSettled: (_data, _error, _vars, valid) => valid?.() ? client.invalidateQueries({ queryKey: ['repositories'] }) : undefined,
  });
  useEffect(() => {
    if (mode === 'weekly' || !result.isSuccess || result.isFetching || mutation.isPending) return;
    const target = Math.max(1, Math.min(result.data.page, result.data.total_pages ?? result.data.page));
    if (page === target) return;
    setParams((old) => {
      const next = new URLSearchParams(old);
      next.set('page', String(target));
      return next;
    }, { replace: true });
  }, [mode, page, result.isSuccess, result.isFetching, result.data, mutation.isPending, setParams]);
  const w = result.data?.weekly;
  const dates = archive.data?.periods.map((p) => p.period_start_date) ?? [];
  const displayed = w?.display_period?.period_start_date ?? date ?? '';
  function week(d: string) {
    navigate('/weekly/' + encodeURIComponent(d) + location.search);
  }
  return (
    <>
      {mode === 'weekly' ? (
        <>
          <div className="gw-hero">
            <h1>
              每周开源榜单 <em>✦</em>
            </h1>
            {!date && <CurrentCollectionSection displayedSnapshot={w?.snapshot?.id} />}
            {!date && w?.current_period && w.display_period && w.current_period.id !== w.display_period.id && (
              <p role="status">当前周期 {w.current_period.period_start_date} · {periodStatus(w.current_period)}，正在展示最近成功榜单 {w.display_period.period_start_date}。 <Link to={'/weekly/' + w.current_period.period_start_date}>查看当前周期</Link></p>
            )}
            {date && <Link to={'/' + location.search}>返回最新榜单</Link>}
            <div className="gw-week">
              <Button
                aria-label="上一周"
                disabled={!w?.previous_date}
                onClick={() => w?.previous_date && week(w.previous_date)}
              >
                ‹
              </Button>
              <select aria-label="榜单日期" value={displayed} onChange={(e) => week(e.target.value)}>
                {!dates.includes(displayed) && <option value={displayed}>{displayed || '最新榜单'}</option>}
                {dates.map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </select>
              <Button
                aria-label="下一周"
                disabled={!w?.next_date}
                onClick={() => w?.next_date && week(w.next_date)}
              >
                ›
              </Button>
              {w?.display_period && (
                <span>
                  {periodStatus(w.display_period)}
                  {w.snapshot && (
                    <>
                      {' '}
                      · {w.snapshot.project_count} 个项目 · 采集于 {beijingTime(w.snapshot.captured_at)}
                      （北京时间）
                    </>
                  )}
                </span>
              )}
            </div>
          </div>
          <div className="gw-filters">
            {appearances.map(([v, label]) => (
              <Button key={v} aria-pressed={appearance === v} onClick={() => change('appearance', v)}>
                {label} {w?.counts[v] ?? '—'}
              </Button>
            ))}
            <select aria-label="语言" value={language} onChange={(e) => change('language', e.target.value)}>
              <option value="">全部语言</option>
              {w?.languages.map((l) => (
                <option key={l.language ?? 'unknown'} value={l.language ?? 'unknown'}>
                  {l.language ?? '未知语言'}
                </option>
              ))}
            </select>
            <select aria-label="排序" value={sort} onChange={(e) => change('sort', e.target.value)}>
              {sorts.map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        </>
      ) : (
        <h1>{mode === 'search' ? '全局搜索' : '我的收藏'}</h1>
      )}
      {mode !== 'weekly' && (
        <div className="gw-filters">
          <form onSubmit={e => { e.preventDefault(); change('q', draft.trim()); }}>
            <input aria-label={mode === 'favorites' ? '搜索收藏' : '搜索关键词'} value={draft} onChange={e => setDraft(e.target.value)} />
            <Button type="submit">搜索</Button>
          </form>
          <form key={language} onSubmit={e => { e.preventDefault(); change('language', String(new FormData(e.currentTarget).get('language') ?? '').trim()); }}>
            <input name="language" aria-label="筛选语言" placeholder="全部语言（unknown 为未知）" defaultValue={language} />
            <Button type="submit">筛选</Button>
          </form>
          <select aria-label="排序" value={mode === 'search' ? searchSort : favoriteSort} onChange={e => change('sort', e.target.value)}>
            { (mode === 'search' ? [['relevance','相关性'],['last_seen','最近上榜'],['appearance_count','上榜次数'],['stars_total','总 Stars'],['stars_period','本周 Stars'],['rank','排名']] : [['favorited_at','收藏时间'],['stars_total','总 Stars']]).map(([v,label]) => <option key={v} value={v}>{label}</option>) }
          </select>
          {mode === 'search' && <select aria-label="排序方向" value={direction} onChange={e => change('direction', e.target.value)}><option value="desc">降序</option><option value="asc">升序</option></select>}
          <Button onClick={() => setParams(mode === 'search' && q ? { q } : {})}>重置筛选</Button>
        </div>
      )}
      {mode !== 'weekly' && (
        <p className="caption">
          {mode === 'search' && q && <>“{q}” · </>}
          {result.data && <>共 {result.data.total} 个项目</>}
        </p>
      )}
      {result.data?.items.some((item) => item.introduction.error_code === 'MODEL_NOT_CONFIGURED') && (
        <div className="notice">
          <Icon name="spark" />
          未配置介绍模型，当前展示已有介绍或项目原文。<Link to="/settings?tab=models">配置 AI 模型</Link>
        </div>
      )}
      {mode === 'weekly' && !date && result.isSuccess && !w?.snapshot && <LivePreview />}
      {mutation.isError && <State kind="error" title={mutation.error.message} />}
      {mode === 'search' && !q ? (
        <State kind="empty" title="请输入搜索关键词" />
      ) : result.isPending ? (
        <State kind="loading" title="加载中" />
      ) : result.isError ? (
        <State kind="error" title={result.error.message} retry={() => void result.refetch()} />
      ) : result.data.items.length === 0 ? (
        <State
          kind="empty"
          title={
            mode === 'weekly' && !date && !w?.snapshot
              ? '暂无正式快照'
              : mode === 'favorites'
                ? '暂无收藏'
                : mode === 'search'
                  ? '没有匹配的项目'
                  : w?.display_period?.status === 'exempt'
                    ? '首次启动周免采，未生成榜单'
                    : w?.display_period?.status === 'missed'
                      ? '本周漏采，未生成榜单'
                      : '暂无项目'
          }
        >
          {mode === 'favorites' ? (
            <Link to="/">去榜单发现项目</Link>
          ) : mode === 'search' ? (
            '请尝试其他关键词'
          ) : (
            date && <Link to="/">查看最近榜单</Link>
          )}
        </State>
      ) : (
        <>
          {result.data.items.map((r) => (
            <article className="gw-repo" key={r.id}>
              <b className="gw-rank">
                {r.metrics.rank === null ? '—' : String(r.metrics.rank).padStart(2, '0')}
              </b>
              <RepositoryAvatar url={r.avatar_url} name={r.name} />
              <div className="gw-repo-body">
                <h2>
                  <Link
                    state={{ returnTo: location.pathname + location.search }}
                    to={
                      '/project/' +
                      encodeURIComponent(r.owner) +
                      '/' +
                      encodeURIComponent(r.name) +
                      (displayed ? '?period_date=' + encodeURIComponent(displayed) : '')
                    }
                  >
                    {r.name}
                  </Link>
                  <small>
                    {r.owner} · {appearances.find(([v]) => v === r.appearance_status)?.[1]}
                  </small>
                </h2>
                <ProjectIntroduction repository={r} compact />
                {mode === 'search' && result.data.matches?.[r.id]?.map((match, index) => {
                  const chars = Array.from(match.text);
                  const valid = Number.isInteger(match.start) && Number.isInteger(match.end) &&
                    match.start >= 0 && match.end > match.start && match.end <= chars.length;
                  return <p className="caption" key={index}>
                    {match.field}: {valid ? <>{chars.slice(0, match.start).join('')}<mark>{chars.slice(match.start, match.end).join('')}</mark>{chars.slice(match.end).join('')}</> : match.text}
                  </p>;
                })}
                <span className="metrics">
                  <b>{r.language ?? '未知语言'}</b> <Icon name="star" size={14} />
                  {r.metrics.stars_total?.toLocaleString() ?? '—'}
                  {r.metrics.stars_period != null && (
                    <small>本周 +{r.metrics.stars_period.toLocaleString()}</small>
                  )}
                  {r.metrics.forks_total != null && (
                    <small>Forks {r.metrics.forks_total.toLocaleString()}</small>
                  )}
                  {mode === 'favorites' && r.favorited_at != null && (
                    <small>收藏于 {beijingTime(r.favorited_at)}（北京时间）</small>
                  )}
                  {r.note_count > 0 && (
                    <Link
                      className="gw-note-link"
                      to={
                        '/project/' +
                        encodeURIComponent(r.owner) +
                        '/' +
                        encodeURIComponent(r.name) +
                        '?' +
                        new URLSearchParams({
                          ...(displayed ? { period_date: displayed } : {}),
                          tab: 'notes',
                        }).toString()
                      }
                    >
                      {r.note_count} 条备注
                    </Link>
                  )}
                  {r.availability === 'deleted' && ' · 已删除'}
                  {r.availability === 'inaccessible' && ' · 暂不可访问'}
                </span>
              </div>
              <div className="gw-actions">
                <Button
                  aria-label="收藏"
                  aria-pressed={r.favorite}
                  disabled={mutation.isPending}
                  onClick={() => mutation.mutate({ id: r.id, enabled: !r.favorite })}
                >
                  <Icon name="star" />
                </Button>
                <Link
                  state={{ returnTo: location.pathname + location.search }}
                  to={
                    '/project/' +
                    encodeURIComponent(r.owner) +
                    '/' +
                    encodeURIComponent(r.name) +
                    (displayed ? '?period_date=' + encodeURIComponent(displayed) : '') +
                    '#assistant'
                  }
                >
                  <Icon name="spark" size={15} /> AI 对话
                </Link>
              </div>
            </article>
          ))}
          {mode !== 'weekly' && (
            <Pagination
              page={result.data.page}
              total={result.data.total}
              size={result.data.page_size}
              onChange={(p) =>
                setParams((old) => {
                  const next = new URLSearchParams(old);
                  next.set('page', String(p));
                  return next;
                })
              }
            />
          )}
        </>
      )}
    </>
  );
}
