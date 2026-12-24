import { statusInterval, overviewInterval } from './polling';
import { Link, Routes, Route, useNavigate, useLocation, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { usePreferences } from '../stores/preferences';
import { Button, State, SearchBox } from '../shared/WeeklyUI';
import { acceptDataEpoch } from '../services/http';
import { collectionService } from '../services/collection';
import { systemService } from '../services/system';
import RepositoryList from '../features/weekly/RepositoryList';
import ArchiveList from '../features/archive/ArchiveList';
import CollectionPage from '../features/collection/CollectionPage';
import TaskPage from '../features/collection/TaskPage';
import SettingsPage from '../features/settings/SettingsPage';
import ProjectPage from '../features/project/ProjectPage';
import { Icon } from '../shared/Icon';
import { useGeneralTheme } from '../features/settings/useGeneralTheme';
import './app.css';
import './stage3.css';

export default function App() {
  const { theme, sidebar, toggleSidebar } = usePreferences();
  const navigate = useNavigate(),
    location = useLocation(),
    [params] = useSearchParams();
  const client = useQueryClient();
  const status = useQuery({
    queryKey: ['system-status'],
    queryFn: ({ signal }) => systemService.status(signal),
    refetchInterval: ({ state }) => state.status === 'error' ? 5_000 : statusInterval(state.data?.data),
    retry: false,
  });
  const [acceptedEpoch, setAcceptedEpoch] = useState<string | null | undefined>(undefined);
  const nextEpoch = status.data?.data_epoch ?? null;
  const state = status.data?.data;
  const recoveryRequired = state?.maintenance_reason === 'DATABASE_RECOVERY_REQUIRED';
  const available = status.isSuccess && !!state?.ready && !state.maintenance_mode;
  const businessReady = available && acceptedEpoch === nextEpoch;
  const generalTheme = useGeneralTheme(businessReady);
  useEffect(() => {
    let active = true;
    const filter = { predicate: (q: { queryKey: readonly unknown[] }) => q.queryKey[0] !== 'system-status' };
    if (!available) {
      acceptDataEpoch(undefined);
      setAcceptedEpoch(undefined);
      void client.cancelQueries(filter);
    } else if (acceptedEpoch !== nextEpoch) {
      void client.cancelQueries(filter).then(() => {
        if (!active) return;
        client.removeQueries(filter);
        client.getMutationCache().clear();
        acceptDataEpoch(nextEpoch);
        setAcceptedEpoch(nextEpoch);
      });
    }
    return () => { active = false; };
  }, [available, nextEpoch, acceptedEpoch, client]);
  const work = useQuery({
    queryKey: ['collection','overview'],
    queryFn: ({signal}) => collectionService.overview(signal),
    enabled: businessReady,
    refetchInterval: ({ state }) => {
      if (!businessReady) return false;
      if (state.status === 'error') return 30_000;
      return overviewInterval(state.data, Date.now(), state.dataUpdatedAt);
    },
  });
  const previousWork = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!businessReady) { previousWork.current = undefined; return; }
    if (!work.isSuccess) return;
    const counts = work.data.introductions;

    const signature = JSON.stringify({
      counts,
      revision: work.data.introduction_revision ?? 0,
    });
    if (previousWork.current !== undefined && previousWork.current !== signature) {
      void client.invalidateQueries({queryKey:['repositories']});
      void client.invalidateQueries({queryKey:['project']});
    }
    previousWork.current = signature;
  }, [businessReady, work.data, work.isSuccess, client]);
  const weekly = location.pathname === '/' || location.pathname.startsWith('/weekly/');
  const links = [
    ['/', '每周榜单', 'board'],
    ['/favorites', '我的收藏', 'star'],
    ['/archive', '历史归档', 'archive'],
    ['/missing', '漏采记录', 'calendar'],
    ['/collection', '采集管理', 'sync'],
    ['/settings', '系统设置', 'settings'],
  ] as const;
  const [drawer, open] = useState(false);
  const project = location.pathname.startsWith('/project/');
  const main = useRef<HTMLElement>(null);
  const scrollPositions = useRef(new Map<string, number>());
  useEffect(() => {
    open(false);
    const element = main.current;
    if (!element) return;
    const key = location.pathname + location.search;
    const list = weekly || location.pathname === '/search' || location.pathname === '/favorites';
    const target = list ? scrollPositions.current.get(key) ?? 0 : 0;
    let frame = 0;
    let observer: ResizeObserver | undefined;
    if (!location.hash) {
      element.scrollTo(0, target);
      if (target > element.scrollTop) {
        const content = element.firstElementChild;
        if (content) {
          observer = new ResizeObserver(() => {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(() => {
              element.scrollTo(0, target);
              if (element.scrollTop >= target) observer?.disconnect();
            });
          });
          observer.observe(content);
        }
      }
    }
    const stop = () => observer?.disconnect();
    element.addEventListener('wheel', stop, { passive: true });
    element.addEventListener('touchstart', stop, { passive: true });
    return () => {
      if (list) scrollPositions.current.set(key, element.scrollTop);
      observer?.disconnect();
      cancelAnimationFrame(frame);
      element.removeEventListener('wheel', stop);
      element.removeEventListener('touchstart', stop);
    };
  }, [location.key, location.pathname, location.search, location.hash, weekly]);
  useEffect(() => {
    function close(e: KeyboardEvent) {
      if (e.key === 'Escape') open(false);
    }
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, []);
  return (
    <div className="gw-demo" data-theme={theme}>
      <header>
        {!project && (
          <Button
            aria-label="切换侧栏"
            onClick={() => (matchMedia('(max-width: 850px)').matches ? open(!drawer) : toggleSidebar())}
          >
            <Icon name="menu" />
          </Button>
        )}
        <Link className="brand" to="/">
          <Icon name="brand" size={29} />
          GitHub Weekly
        </Link>
        <SearchBox
          value={params.get('q') ?? ''}
          onSearch={(q) => navigate('/search?' + new URLSearchParams({ q }))}
        />
        <a href="https://github.com/trending?since=weekly" target="_blank" rel="noreferrer">
          GitHub Trending ↗
        </a>
        <Button
          aria-label="切换主题"
          disabled={
            !businessReady ||
            !generalTheme.query.isSuccess ||
            generalTheme.saving
          }
          onClick={() => {
            const current =
              generalTheme.query.data?.theme ?? theme;

            const next =
              current === 'light'
                ? 'dark'
                : current === 'dark'
                  ? 'system'
                  : 'light';

            generalTheme.changeTheme(next);
          }}
        >
          <Icon name="theme" />
        </Button>
        {businessReady &&
          generalTheme.save.isError && (
            <span role="alert">
              主题保存失败，请重试
            </span>
          )}
        <Button aria-label="系统设置入口" onClick={() => navigate('/settings')}>
          <Icon name="settings" />
        </Button>
        <small>
          {status.isError
            ? '系统连接失败'
            : !state
              ? '连接中'
              : state.maintenance_mode
                ? '维护中'
                : state.ready
                  ? '系统就绪'
                  : '系统未就绪'}
        </small>
      </header>
      <div className="gw-shell">
        {drawer && <button className="shade" aria-label="关闭菜单" onClick={() => open(false)} />}
        {!project && (
          <aside className={(sidebar ? '' : 'collapsed ') + (drawer ? 'opened' : '')}>
            <nav>
              {links.map(([path, label, icon]) => (
                <Link
                  key={path}
                  aria-current={
                    (
                      path === '/'
                        ? weekly
                        : location.pathname === path || location.pathname.startsWith(path + '/')
                    )
                      ? 'page'
                      : undefined
                  }
                  to={path}
                >
                  <Icon name={icon} />
                  {label}
                </Link>
              ))}
            </nav>
            <h3>按周浏览</h3>
            {businessReady && <ArchiveList compact />}
          </aside>
        )}
        <main ref={main} className={weekly ? 'gw-weekly' : ''}>
          <div className="content">
            {status.isPending ? (
              <State kind="loading" title="正在连接系统" />
            ) : status.isError ? (
              <State kind="error" title={status.error.message} retry={() => void status.refetch()} />
            ) : state?.maintenance_mode ? (
              <State
                kind={recoveryRequired ? 'error' : 'loading'}
                title={recoveryRequired ? '数据库启动检查失败' : state.maintenance_reason ?? '系统维护中'}
                retry={() => void status.refetch()}
              >
                {recoveryRequired && (
                  <p>请查看后端日志，排查后重启后端。重试仅刷新状态，请勿删除数据库。</p>
                )}
                {state.active_restore_id && <p role="status">数据恢复正在进行，完成后将自动重新加载业务数据。</p>}
              </State>
            ) : !state?.ready ? (
              <State kind="loading" title="系统尚未就绪" retry={() => void status.refetch()} />
            ) : !businessReady ? (
              <State kind="loading" title="正在同步系统数据" />
            ) : (
              <Routes>
                <Route path="/" element={<RepositoryList mode="weekly" />} />
                <Route path="/weekly/:date" element={<RepositoryList mode="weekly" />} />
                <Route path="/search" element={<RepositoryList mode="search" />} />
                <Route path="/favorites" element={<RepositoryList mode="favorites" />} />
                <Route path="/project/:owner/:repo" element={<ProjectPage />} />
                <Route
                  path="/archive"
                  element={
                    <>
                      <h1>历史归档</h1>
                      <ArchiveList />
                    </>
                  }
                />
                <Route
                  path="/missing"
                  element={
                    <>
                      <h1>漏采记录</h1>
                      <ArchiveList missed />
                    </>
                  }
                />
                <Route path="/collection" element={<CollectionPage />} />
                <Route path="/collection/:runId" element={<TaskPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route
                  path="*"
                  element={
                    <>
                      <State kind="empty" title="404" />
                      <Link to="/">返回首页</Link>
                    </>
                  }
                />
              </Routes>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
