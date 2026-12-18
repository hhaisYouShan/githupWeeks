import { useEffect, useRef, useState } from 'react';
import { GithubFilled } from '@ant-design/icons';
import { Icon, Logo, Metrics } from './Artwork';
import { archive, boards, missed, weeks, type Entry } from './weeklyData';
import { Panel, type PanelState } from './Panel';
import { Sidebar, Gaps, type Page } from './Archive';
import { Detail } from './Detail';
import './App.css';

const headings = { weekly: '每周开源榜单', saved: '我的收藏', missing: '漏采榜单' };

type Theme = 'light' | 'dark' | 'system';
function readTheme(): Theme {
  const value = localStorage.getItem('weekly.theme');
  return value === 'light' || value === 'dark' || value === 'system' ? value :
    localStorage.getItem('weekly.dark') === null ? 'system' : localStorage.getItem('weekly.dark') === 'true' ? 'dark' : 'light';
}
function currentPage(): {page: Page; week: number} {
  const hash = location.hash;
  if (hash === '#/favorites') return {page: 'saved', week: 0};
  if (hash === '#/missing') return {page: 'missing', week: 0};
  const date = hash.startsWith('#/weekly/') ? hash.slice(9) : '';
  return {page: 'weekly', week: Math.max(0, archive.findIndex(w => w.date === date))};
}
function currentProject() {
  if (!location.hash.startsWith('#/project/')) return;
  const [, , date, owner, name] = location.hash.split('/');
  const index = archive.findIndex(w => w.date === date);
  const project = boards[index]?.find(p => p.repo === owner + '/' + name);
  return project ? { project, index } : undefined;
}

const filters = ['全部项目', '首次上榜', '连续上榜', '再次上榜', '状态不确定'];
const appearances = ['all', 'first', 'consecutive', 'returning', 'uncertain'];
const scenarios = ['正常展示', '加载中', '加载失败', '空榜单'];
const orders = ['默认排名', '本周新增', '总 Stars', 'Forks'];

function Selector({ label, icon, value, items, onSelect }: {
  label: string; icon: 'calendar' | 'sort' | 'code'; value: number; items: string[]; onSelect: (index: number) => void;
}) {
  return <label className={'selector ' + icon}>
    <Icon name={icon} size={17}/>{items[value]}<Icon name="down" size={14}/>
    <select aria-label={label} value={value} onChange={e => onSelect(Number(e.target.value))}>
      {items.map((s, i) => <option key={s} value={i}>{s}</option>)}
    </select>
  </label>;
}

export default function App() {
  const [detail, setDetail] = useState(currentProject);
  const [collapsed, setCollapsed] = useState(false);
  const [page, setPage] = useState<Page>(() => currentPage().page);
  const [week, setWeek] = useState(detail?.index ?? currentPage().week);
  const returnPosition = useRef<number>();
  const [toast, setToast] = useState('');
  const toastTimer = useRef<number>();
  useEffect(() => () => window.clearTimeout(toastTimer.current), []);
  function notify(message: string) {
    window.clearTimeout(toastTimer.current);
    setToast(message);
    toastTimer.current = window.setTimeout(() => setToast(''), 2200);
  }
  const onBoard = page === 'weekly';
  const inSaved = page === 'saved';
  const [filter, setFilter] = useState(0);
  const [scenario, setScenario] = useState(0);
  const [summaryOverrides, setSummaryOverrides] = useState<Record<string, string>>({});
  useEffect(() => {
    if (scenario !== 1) return;
    const timer = window.setTimeout(() => setScenario(0), 900);
    return () => window.clearTimeout(timer);
  }, [scenario]);
  const [language, setLanguage] = useState('全部语言');
  const [order, setOrder] = useState(0);
  const [query, setQuery] = useState('');
  const [panel, setPanel] = useState<PanelState>();
  const [saved, setSaved] = useState<string[]>(() => JSON.parse(localStorage.getItem('weekly.saved') || '[]'));
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [systemDark, setSystemDark] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches);
  const dark = theme === 'dark' || (theme === 'system' && systemDark);
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)');
    const change = () => setSystemDark(media.matches);
    media.addEventListener('change', change);
    change();
    return () => media.removeEventListener('change', change);
  }, []);
  useEffect(() => {
    localStorage.setItem('weekly.theme', theme);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  }, [theme, dark]);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    function focusSearch(e: KeyboardEvent) {
      if (!search.current || document.querySelector('dialog[open]') || document.activeElement === search.current) return;
      if ((e.key === '/' && !((e.target as HTMLElement)?.closest('input, textarea, select, [contenteditable=true]'))) || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k')) {
        e.preventDefault();
        search.current?.focus();
      }
    }
    function onHistory() {
      const project = currentProject();
      setPanel(undefined);
      setDetail(project);
      if (!project) {
        const route = currentPage();
        setPage(route.page); setWeek(route.week);
        if (returnPosition.current === undefined) {
          setFilter(0); setQuery(''); setLanguage('全部语言'); setOrder(0);
        }
      } else {
        setWeek(project.index);
      }
      requestAnimationFrame(() => window.scrollTo(0, project ? 0 : returnPosition.current ?? 0));
    }
    window.addEventListener('popstate', onHistory);
    window.addEventListener('keydown', focusSearch);
    return () => {
      window.removeEventListener('popstate', onHistory);
      window.removeEventListener('keydown', focusSearch);
    };
  }, []);

  function reset() {
    setFilter(0); setQuery(''); setLanguage('全部语言'); setOrder(0); setScenario(0);
  }

  function openProject(project: Entry) {
    returnPosition.current = window.scrollY;
    history.pushState(null, '', '#/project/' + archive[week].date + '/' + project.repo);
    setPanel(undefined);
    setDetail({ project, index: week });
    window.scrollTo(0, 0);
  }

  function back() {
    if (returnPosition.current !== undefined) history.back();
    else navigate('weekly', week);
  }

  function navigate(target: Page, index = 0) {
    const hash = target === 'saved' ? '#/favorites' : target === 'missing' ? '#/missing' : '#/weekly/' + archive[index].date;
    if (location.hash !== hash) history.pushState(null, '', hash);
    setDetail(undefined);
    setPanel(undefined);
    returnPosition.current = undefined;
    setPage(target); setWeek(index); reset();
    window.scrollTo(0, 0);
  }

  function toggleSaved(repo: string) {
    const next = saved.includes(repo) ? saved.filter(r => r !== repo) : [repo, ...saved];
    setSaved(next);
    localStorage.setItem('weekly.saved', JSON.stringify(next));
    notify(next.includes(repo) ? '已收藏项目' : '已取消收藏');
  }

  const data = inSaved ? boards[0].filter(p => saved.includes(p.repo)) : boards[week];
  const choices = ['全部语言', ...new Set(data.map(p => p.language))];
  const counts = appearances.map((a, i) => i === 0 ? data.length : data.filter(p => p.appearance === a).length);
  const keyword = query.trim().toLowerCase();
  const matches = (p: Entry) => [p.repo, p.language, p.description].join(' ').toLowerCase().includes(keyword);
  const visible = data.filter(p => matches(p) && (language === '全部语言' || p.language === language)
    && (!filter || p.appearance === appearances[filter]));
  const field = (['rank', 'gain', 'stars', 'forks'] as const)[order];
  if (order) visible.sort((a,b) => b[field] - a[field]);

  function bookmark(repo: string) {
    const active = saved.includes(repo);
    const label = active ? '取消收藏' : '收藏项目';
    return <button className="icon-button" aria-pressed={active} aria-label={label} title={label}
      onClick={() => {
        toggleSaved(repo);
        if (inSaved && visible.length === 1) setLanguage('全部语言');
      }}>
      <Icon name="bookmark" size={20} filled={active}/>
    </button>;
  }

  const gap = page === 'missing' || (onBoard && archive[week].status === '漏采');
  const title = collapsed ? '展开侧栏' : '收起侧栏';
  return <div className={dark ? 'weekly dark' : 'weekly'}>
    <header>
      <div className="header-inner">
        <button className="brand" onClick={() => navigate('weekly')}><GithubFilled/>GitHub Weekly</button>
        {detail ? <button className="back" onClick={back}>
          <Icon name="back"/>{inSaved ? '返回收藏' : '返回榜单'}
          <span>{weeks[detail.index]}</span>
        </button> : <>
          <button className="icon-button" aria-label={title} title={title} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
            <Icon name="sidebar" size={20}/>
          </button>
          <div className="search">
            <Icon name="search"/>
            <input ref={search} aria-label="搜索项目" placeholder={gap ? '搜索最新周榜...' : '搜索项目...'} value={query}
              onChange={e => {
                if (gap) navigate('weekly');
                setQuery(e.target.value);
              }} onKeyDown={e => { if (e.key === 'Escape') setQuery(''); }}/>
            {query ? <button aria-label="清空搜索" onClick={() => setQuery('')}><Icon name="close" size={16}/></button> : <kbd>/</kbd>}
          </div>
        </>}
        <a className="source" href="https://github.com/trending?since=weekly" target="_blank" rel="noreferrer">GitHub Trending <Icon name="link" size={14}/></a>
        <label className="theme-control icon-button" title="主题设置">
          <Icon name={dark ? 'moon' : 'sun'} size={20}/>
          <select aria-label="主题设置" value={theme} onChange={e => setTheme(e.target.value as Theme)}>
            <option value="light">浅色</option><option value="dark">深色</option><option value="system">跟随系统</option>
          </select>
        </label>
        <button className="icon-button" aria-label="设置" title="设置"
          onClick={() => setPanel({ view: 'settings' })}><Icon name="settings" size={20}/></button>
      </div>
    </header>
    {detail && <Detail key={detail.project.repo} project={detail.project} week={detail.index} bookmark={bookmark(detail.project.repo)}/>}
    <div hidden={!!detail}>
      <div className="board-layout">
        {!collapsed && <Sidebar page={page} week={week} navigate={navigate} saved={saved.length}/>}
        <div className="stage">
          <section className="hero">
            <div className="wrap">
              <h1>{headings[page]}
                <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
                  <path fill="#ff6b21" d="M10 9h4v7h3v3h7v4h-7v3h-3v7h-4v-7H7v-3H0v-4h7v-3h3Z"/>
                  <path fill="#ffa44d" d="M26 0h3v5h5v3h-5v5h-3V8h-5V5h5z"/>
                </svg>
              </h1>
              {onBoard ? <div className="date-line">
                <button title="上一周" aria-label="上一周" disabled={week === weeks.length - 1} onClick={() => navigate('weekly', week + 1)}><Icon name="prev" size={16}/></button>
                <Selector icon="calendar" label="选择周榜" items={weeks} value={week} onSelect={i => navigate('weekly', i)}/>
                <button title="下一周" aria-label="下一周" disabled={!week} onClick={() => navigate('weekly', week - 1)}><Icon name="next" size={16}/></button>
                <span>{archive[week].status} · {archive[week].collectedAt ? archive[week].collectedAt + ' 北京时间 · ' + boards[week].length + ' 个项目（模拟）' : '未保存榜单'}</span>
              </div> : <p>{inSaved ? '已收藏 ' + saved.length + ' 个项目' : '共 ' + missed.length + ' 周未保存榜单 · 演示记录'}</p>}
            </div>
          </section>
          <main className="wrap">
            {gap ? <Gaps week={onBoard ? week : undefined} navigate={navigate}/> : <>
              {onBoard && <div className="demo-scenario"><label>演示状态 <select value={scenario} onChange={e => setScenario(Number(e.target.value))}>{scenarios.map((label, i) => <option key={label} value={i}>{label}</option>)}</select></label></div>}
              {onBoard && scenario !== 0 ? <section className="empty" role="status">{scenario === 1 ? <p>正在加载榜单…</p> : scenario === 2 ? <><p>榜单加载失败（模拟）</p><button onClick={() => setScenario(1)}>重新加载</button></> : <><p>本周暂无项目（模拟）</p><button onClick={() => setScenario(0)}>恢复演示榜单</button></>}</section> : <>
              <div className="toolbar">
                <div className="filter">
                  {filters.map((item, i) => <button key={item} aria-pressed={filter === i}
                    onClick={() => setFilter(i)}>{item}<span>{counts[i]}</span></button>)}
                </div>
                <Selector label="编程语言" icon="code" value={Math.max(0, choices.indexOf(language))} items={choices} onSelect={i => setLanguage(choices[i])}/>
                <Selector label="排序方式" icon="sort" value={order} items={orders} onSelect={setOrder}/>
              </div>
              {visible.map(project => {
                const [owner, name] = project.repo.split('/');
                const details = () => openProject(project);
                const summaryKey = archive[week].date + '/' + project.repo;
                const summaryStatus = summaryOverrides[summaryKey] || project.summaryStatus;
                return <article key={project.repo}>
                  <div className={'rank' + (project.rank <= 3 ? ' top' : '')}>{String(project.rank).padStart(2, '0')}</div>
                  <button className="avatar" aria-label={'查看 ' + name} onClick={details}><Logo owner={owner}/></button>
                  <div className="info">
                    <div className="repo">
                      <button onClick={details}>{name}</button>
                      <span className="owner">{owner}</span>
                      {project.appearance === 'first' ? <small className="new">首次观察到上榜</small> : <small>{project.appearance === 'consecutive' ? (project.streakUncertain ? '至少连续 ' : '连续 ') + project.streak + ' 周' : project.appearance === 'uncertain' ? '上榜状态不确定' : '再次上榜'}</small>}
                    </div>
                    {summaryStatus === 'ready' ? <p onClick={details}>{project.description}</p> : <p className="summary-state">{summaryStatus === 'pending' ? '中文介绍生成中（模拟）' : '中文介绍生成失败（模拟）'} <button onClick={() => setSummaryOverrides(old => ({...old, [summaryKey]: 'ready'}))}>{summaryStatus === 'pending' ? '模拟生成完成' : '模拟重试'}</button></p>}
                    <Metrics project={project}/>
                  </div>
                  <div className="actions">
                    {bookmark(project.repo)}
                    <a className="icon-button" href={'https://github.com/' + project.repo} target="_blank"
                      rel="noreferrer" aria-label="前往 GitHub" title="前往 GitHub"><Icon name="link" size={19}/></a>
                    <button className="chat-button" onClick={() => setPanel({ view: 'chat', project })}>
                      <Icon name="ai" size={17}/>AI 对话
                    </button>
                  </div>
                </article>;
              })}
              </>}
            </>}
            {!gap && (!onBoard || scenario === 0) && !visible.length &&
              <div className="empty">
                {inSaved && !saved.length ? <><p>还没有收藏项目</p><button onClick={() => navigate('weekly')}>浏览每周榜单</button></>
                  : <><p>没有匹配的项目</p><button onClick={reset}>清除筛选</button></>}
              </div>}
            <footer>GitHub Weekly <span>·</span> 演示数据 <span>·</span>
              <a target="_blank" rel="noreferrer" href="https://github.com/trending?since=weekly">GitHub Trending Weekly <Icon name="link" size={13}/></a>
            </footer>
          </main>
        </div>
      </div>
    </div>
    {toast && !panel && <div className="weekly-toast" role="status">{toast}</div>}
    {panel && <Panel state={panel} close={() => setPanel(undefined)} detail={openProject} bookmark={bookmark}/>}
  </div>;
}
