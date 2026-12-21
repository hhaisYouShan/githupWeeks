import { Link, Routes, Route, useNavigate, useLocation, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { usePreferences } from '../stores/preferences';
import { Button, State, SearchBox } from '../shared/WeeklyUI';
import { systemService } from '../services/system';
import RepositoryList from '../features/weekly/RepositoryList';
import ArchiveList from '../features/archive/ArchiveList';
import CollectionPage from '../features/collection/CollectionPage';
import TaskPage from '../features/collection/TaskPage';
import SettingsPage from '../features/settings/SettingsPage';
import ProjectPage from '../features/project/ProjectPage';
import { Icon } from '../shared/Icon';
import './app.css';

export default function App() {
  const { theme, sidebar, toggleSidebar, setTheme } = usePreferences();
  const navigate = useNavigate(),
    location = useLocation(),
    [params] = useSearchParams();
  const client = useQueryClient();
  const status = useQuery({
    queryKey: ['system-status'],
    queryFn: ({ signal }) => systemService.status(signal),
    refetchInterval: 15000,
    retry: false,
  });
  const epoch = useRef<string | null>(null);
  useEffect(() => {
    const next = status.data?.data_epoch;
    if (!next) return;
    if (epoch.current && epoch.current !== next) {
      void client
        .cancelQueries({ predicate: (q) => q.queryKey[0] !== 'system-status' })
        .then(() => client.resetQueries({ predicate: (q) => q.queryKey[0] !== 'system-status' }));
    }
    epoch.current = next;
  }, [status.data?.data_epoch, client]);
  const state = status.data?.data;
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
  useEffect(() => {
    open(false);
    if (!location.hash) main.current?.scrollTo(0, 0);
  }, [location.key]);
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
          onClick={() => setTheme(theme === 'light' ? 'dark' : theme === 'dark' ? 'system' : 'light')}
        >
          <Icon name="theme" />
        </Button>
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
            <ArchiveList compact />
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
                kind="error"
                title={state.maintenance_reason ?? '系统维护中'}
                retry={() => void status.refetch()}
              />
            ) : !state?.ready ? (
              <State kind="loading" title="系统尚未就绪" retry={() => void status.refetch()} />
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
