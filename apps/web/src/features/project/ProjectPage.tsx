import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom';
import AssistantPanel from '../assistant/AssistantPanel';
import ProjectIntroduction from './ProjectIntroduction';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { captureDataEpoch } from '../../services/http';
import { weeklyService } from '../../services/weekly';
import type { Detail } from '../../services/contracts';
import { Button, RepositoryAvatar, State } from '../../shared/WeeklyUI';
import { beijingTime } from '../weekly/board';
import './readme.css';

function ProjectHistory({ id }: { id: string }) {
  const history = useQuery({
    queryKey: ['history', id],
    queryFn: ({ signal }) => weeklyService.history(id, signal),
  });
  if (history.isPending) return <State kind="loading" title="加载上榜历史" />;
  if (history.isError)
    return <State kind="error" title={history.error.message} retry={() => void history.refetch()} />;
  return (
    <section>
      <h2>上榜历史</h2>
      {history.data.points.length === 0 ? (
        <State kind="empty" title="暂无历史" />
      ) : (
        <table>
          <thead>
            <tr>
              <th>周期</th>
              <th>排名</th>
              <th>新增 Stars</th>
            </tr>
          </thead>
          <tbody>
            {history.data.points.map((point) => (
              <tr key={point.period.id}>
                <td>{point.period.period_start_date}</td>
                <td>{point.metrics?.rank ?? '—'}</td>
                <td>{point.metrics?.stars_period ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function ProjectReadme({ repository, readme }: Detail) {
  const client = useQueryClient();
  const refresh = useMutation({
    mutationFn: () => weeklyService.refreshReadme(repository.id),
    onMutate: () => captureDataEpoch(),
    onSettled: (_data, _error, _vars, valid) => valid?.() ? client.invalidateQueries({ queryKey: ['project'] }) : undefined,
  });
  const { markdown, fetch_status, active_task_id, manual_refresh_active } = readme;
  const state = active_task_id
    ? manual_refresh_active
      ? '手动刷新中'
      : '自动获取中'
    : {
        pending: '等待获取',
        running: '正在获取',
        succeeded: '已获取',
        failed: '获取失败',
        inaccessible: '仓库暂不可访问',
        not_found: '暂无 README',
        rate_limited: 'GitHub 限流',
        interrupted: '获取中断',
      }[fetch_status];
  const original = readme.source_url?.startsWith('https://github.com/')
    ? readme.source_url
    : `https://github.com/${repository.full_name}#readme`;

  // 相对路径从 README 所在目录解析，/ 开头的路径从仓库根目录解析。
  function resolve(path: string | undefined, image = false) {
    if (!path) return;
    const base = image
      ? `https://raw.githubusercontent.com/${repository.full_name}`
      : `https://github.com/${repository.full_name}/blob`;
    const root = `${base}/${encodeURIComponent(readme.branch || 'HEAD')}/`;
    const file = (readme.file_path || 'README.md').split('/').map(encodeURIComponent).join('/');
    try {
      const fromRoot = path.startsWith('/') && !path.startsWith('//');
      const url = fromRoot ? new URL(path.slice(1), root) : new URL(path, root + file);
      if (url.protocol === 'https:' || (!image && url.protocol === 'http:')) return url.href;
    } catch {
      return;
    }
  }

  return (
    <section aria-label="README">
      <div className="gw-toolbar">
        <h2>README</h2>
        <a href={original} target="_blank" rel="noopener noreferrer">
          查看原文
        </a>
        <Button disabled={refresh.isPending || manual_refresh_active} onClick={() => refresh.mutate()}>
          刷新 README
        </Button>
      </div>
      <p role="status">
        {state}
        {markdown && (
          <>
            {' '}
            · {fetch_status !== 'succeeded' && '历史缓存 '}v{readme.content_version} · 更新于{' '}
            {beijingTime(readme.fetched_at)}
          </>
        )}
        {readme.checked_at && <> · 检查于 {beijingTime(readme.checked_at)}</>}
      </p>
      {refresh.isError && <State kind="error" title={refresh.error.message} />}
      {markdown && (
        <article className="gw-readme">
          <Markdown
            skipHtml
            remarkPlugins={[remarkGfm]}
            components={{
              a: ({ href, children }) => (
                <a href={resolve(href)} target="_blank" rel="noopener noreferrer">
                  {children}
                </a>
              ),
              img: ({ src, alt }) => (
                <img
                  loading="lazy"
                  src={resolve(src, true)}
                  alt={alt || '图片加载失败'}
                  referrerPolicy="no-referrer"
                />
              ),
            }}
          >
            {markdown}
          </Markdown>
        </article>
      )}
    </section>
  );
}
export default function ProjectPage() {
  const { owner = '', repo = '' } = useParams();
  const [params] = useSearchParams();
  const period = params.get('period_date') ?? undefined;
  const client = useQueryClient();
  const detail = useQuery({
    queryKey: ['project', owner, repo, period],
    queryFn: ({ signal }) => weeklyService.resolve(owner, repo, signal, period),
    refetchInterval: ({ state: { data } }) =>
      data?.readme.active_task_id ||
      data?.metadata_refresh_active ||
      data?.repository.introduction.active_task_id
        ? 1500
        : false,
  });
  const favorite = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => weeklyService.favorite(id, enabled),
    onMutate: () => captureDataEpoch(),
    onSettled: (_data, _error, _vars, valid) =>
      valid?.() ? Promise.all([
        client.invalidateQueries({ queryKey: ['project'] }),
        client.invalidateQueries({ queryKey: ['repositories'] }),
      ]) : undefined,
  });
  const { hash, state: navigationState } = useLocation();
  const candidate = navigationState?.returnTo;
  const returnTo = typeof candidate === 'string' && /^\/(?:weekly\/[^/?#]+|search|favorites)?(?:\?[^#]*)?$/.test(candidate)
    ? candidate : period ? '/weekly/' + encodeURIComponent(period) : '/';
  const loaded = !!detail.data;
  useEffect(() => {
    if (loaded && hash === '#assistant') document.getElementById('assistant')?.scrollIntoView();
  }, [hash, loaded]);
  if (detail.isPending) return <State kind="loading" title="加载项目详情" />;
  const error = detail.isError && (
    <State kind="error" title={detail.error.message} retry={() => void detail.refetch()} />
  );
  if (!detail.data) return error;
  const { repository: r, chat_gate, metadata_refresh_active, metadata_fields } = detail.data;
  return (
    <section className="gw-detail">
      <Link to={returnTo}>← {returnTo.startsWith('/search') ? '返回搜索' : returnTo.startsWith('/favorites') ? '返回收藏' : '返回榜单'}</Link>
      {error}
      <div className="gw-project-head">
        <RepositoryAvatar url={r.avatar_url} name={r.name} />
        <div>
          <h1>{r.full_name}</h1>
          <p>
            {r.language ?? '未知语言'} · License {r.license ?? '—'}
          </p>
        </div>
        <a href={r.url} target="_blank" rel="noopener noreferrer">
          GitHub
        </a>
        <Button
          disabled={favorite.isPending}
          onClick={() => favorite.mutate({ id: r.id, enabled: !r.favorite })}
        >
          {r.favorite ? '取消收藏' : '收藏'}
        </Button>
      </div>
      {favorite.isError && <State kind="error" title={favorite.error.message} />}
      <div className="summary">
        {[
          ['榜单周期', r.metrics.period_date],
          ['排名', r.metrics.rank],
          ['Stars', r.metrics.stars_total],
          ['本周新增', r.metrics.stars_period],
          ['Forks', r.metrics.forks_total],
        ].map(([label, value]) => (
          <div key={label}>
            <small>{label}</small>
            <strong>{value?.toLocaleString() ?? '—'}</strong>
          </div>
        ))}
      </div>
      <p>
        资料更新于 {beijingTime(r.metadata_updated_at)}
        {metadata_refresh_active
          ? ' · 正在更新'
          : metadata_fields.some((field) => field.fetch_status !== 'succeeded') && ' · 部分资料未能更新'}
        {r.availability === 'inaccessible' && ' · 暂不可访问'}
        {r.availability === 'deleted' && ' · 仓库已删除'}
      </p>
      {r.topics.length > 0 && <p>Topics · {r.topics.join(' · ')}</p>}
      <ProjectIntroduction key={'intro-' + r.id} repository={r} />
      <div className="reading">
        <div className="supplement">
          <AssistantPanel key={r.id} repositoryId={r.id} gate={chat_gate} readme={detail.data.readme} />
          <ProjectHistory id={r.id} />
        </div>
        <ProjectReadme key={'readme-' + r.id} {...detail.data} />
      </div>
    </section>
  );
}
