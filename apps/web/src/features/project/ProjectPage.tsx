import { useReadmeTranslation } from './ReadmeTranslation';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom';
import FloatingAssistant from '../assistant/AssistantPanel';
import ProjectIntroduction from './ProjectIntroduction';
import ProjectNotes from './ProjectNotes';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { captureDataEpoch } from '../../services/http';
import { weeklyService } from '../../services/weekly';
import type { Detail } from '../../services/contracts';
import { Button, RepositoryAvatar, State } from '../../shared/WeeklyUI';
import './readme.css';
import './notes.css';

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
  const translation = useReadmeTranslation(readme);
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
        {translation.controls}
        <a href={original} target="_blank" rel="noopener noreferrer">
          查看原文
        </a>
      </div>
      {(!markdown || fetch_status !== 'succeeded' || active_task_id) && (
        <p role="status">{state}{markdown && ' · 显示历史缓存'}</p>
      )}
      {markdown && (
        <article className="gw-readme" tabIndex={0} aria-label="README 正文">
          <Markdown
            skipHtml
            remarkPlugins={[remarkGfm, translation.translateText]}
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
  const [tab, setTab] = useState<'readme' | 'history' | 'notes'>(() => {
    const value = params.get('tab');
    return value === 'readme' || value === 'history' || value === 'notes'
      ? value
      : 'readme';
  });
  const [notesOpened, setNotesOpened] = useState(
    () => params.get('tab') === 'notes',
  );
  useEffect(() => {
    const value = params.get('tab');
    setTab(
      value === 'readme' || value === 'history' || value === 'notes'
        ? value
        : 'readme',
    );
  }, [owner, repo, params]);
  useEffect(() => {
    if (tab === 'notes') setNotesOpened(true);
  }, [tab]);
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
      <ProjectIntroduction
        key={'intro-' + r.id}
        repository={r}
        compact
        renderHeader={(action) => (
          <div className="gw-project-head">
            <RepositoryAvatar url={r.avatar_url} name={r.name} />
            <div>
              <p className="gw-detail-owner">{r.full_name.split('/')[0]}</p>
              <h1>{r.name}</h1>
              <p>
                License {r.license ?? '—'}
              </p>
            </div>
            <div className="gw-detail-actions">
              {action}
              <a className="gw-detail-github" href={r.url} target="_blank" rel="noopener noreferrer">
                GitHub
              </a>
              <Button
                disabled={favorite.isPending}
                onClick={() => favorite.mutate({ id: r.id, enabled: !r.favorite })}
              >
                {r.favorite ? '取消收藏' : '收藏'}
              </Button>
            </div>
          </div>
        )}
      />
      {favorite.isError && <State kind="error" title={favorite.error.message} />}
      <div className="gw-detail-metrics">
        <span>{r.language ?? '未知语言'}</span>
        <span>☆ {r.metrics.stars_total?.toLocaleString() ?? '—'} Stars</span>
        <span>{r.metrics.forks_total?.toLocaleString() ?? '—'} Forks</span>
        <span className="gw-detail-growth">↗ {r.metrics.stars_period == null ? '—' : '+' + r.metrics.stars_period.toLocaleString()} 本周新增</span>
        <span>排名 #{r.metrics.rank ?? '—'}</span>
        <span>榜单周期 {r.metrics.period_date ?? '—'}</span>
      </div>
      {(metadata_refresh_active || metadata_fields.some((field) => field.fetch_status !== 'succeeded') || r.availability === 'inaccessible' || r.availability === 'deleted') && <p role="status">
        {metadata_refresh_active
          ? ' · 正在更新'
          : metadata_fields.some((field) => field.fetch_status !== 'succeeded') && ' · 部分资料未能更新'}
        {r.availability === 'inaccessible' && ' · 暂不可访问'}
        {r.availability === 'deleted' && ' · 仓库已删除'}
      </p>}
      <div className="reading gw-detail-reading">
        <FloatingAssistant key={r.id} repositoryId={r.id} gate={chat_gate}
          readme={detail.data.readme} openOnEntry={hash === '#assistant'} />
        <div className="gw-detail-content">
          <div className="gw-detail-tabs" role="group" aria-label="项目内容">
            <button type="button" aria-pressed={tab === 'readme'} onClick={() => setTab('readme')}>README</button>
            <button type="button" aria-pressed={tab === 'history'} onClick={() => setTab('history')}>上榜记录</button>
            <button type="button" aria-pressed={tab === 'notes'} onClick={() => setTab('notes')}>我的备注（{r.note_count ?? 0}）</button>
          </div>
          {tab === 'readme' && <ProjectReadme key={[r.id, detail.data.readme.content_hash, detail.data.readme.translation_revision].join(':')} {...detail.data} />}
          {tab === 'history' && <ProjectHistory id={r.id} />}
          {notesOpened && (
            <div hidden={tab !== 'notes'}>
              <ProjectNotes key={'notes-' + r.id} repositoryId={r.id} />
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
