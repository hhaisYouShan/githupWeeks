import { useEffect, useRef, useState } from 'react';
import { Icon } from './Artwork';
import { archive, boards, missed } from './weeklyData';

export type Page = 'weekly' | 'saved' | 'missing';
export type Navigate = (page: Page, index?: number) => void;

const years = [...new Set(archive.map(w => w.year))].map(year => {
  const entries = archive.filter(w => w.year === year);
  const months = [...new Set(entries.map(w => w.month))].map(month => {
    const days = entries.filter(w => w.month === month);
    return { month, days, count: days.filter(w => w.status === '漏采').length };
  });
  return { year, months, count: entries.filter(w => w.status === '漏采').length };
});

export function Sidebar({ page, week, navigate, saved }: {
  page: Page; week: number; navigate: Navigate; saved: number;
}) {
  const [closed, setClosed] = useState<string[]>(years.flatMap(y =>
    y.months.slice(2).map(m => y.year + m.month)));
  const rail = useRef<HTMLElement>(null);
  useEffect(() => {
    if (page !== 'weekly') return;
    const { year, month } = archive[week];
    setClosed(keys => keys.filter(key => key !== year && key !== year + month));
    const frame = requestAnimationFrame(() => {
      const item = rail.current?.querySelector('[aria-current="date"]');
      item?.scrollIntoView({ block: 'nearest' });
    });
    return () => cancelAnimationFrame(frame);
  }, [week, page]);

  const toggle = (key: string) => setClosed(keys => keys.includes(key) ? keys.filter(k => k !== key) : [...keys, key]);
  return <aside className="sidebar">
    <nav aria-label="主菜单">
      <button aria-current={page === 'weekly' ? 'page' : undefined} onClick={() => navigate('weekly')}>
        <Icon name="trend"/>每周榜单
      </button>
      <button aria-current={page === 'saved' ? 'page' : undefined} onClick={() => navigate('saved')}>
        <Icon name="bookmark"/>我的收藏<span>{saved}</span>
      </button>
    </nav>
    <div className="archive-title"><Icon name="history" size={15}/>榜单归档</div>
    <button className="missing-nav" aria-current={page === 'missing' ? 'page' : undefined} onClick={() => navigate('missing')}>
      <Icon name="warning" size={17}/>漏采榜单<span>{missed.length}</span>
    </button>
    <section className="timeline" ref={rail} aria-label="按周查看">
      {years.map(({year, count, months}) => <div key={year}>
        <button className="year" onClick={() => toggle(year)} aria-expanded={!closed.includes(year)}>
          {year} 年 {closed.includes(year) && count > 0 && <small>漏采 {count}</small>}
          <Icon name={closed.includes(year) ? 'next' : 'down'} size={15}/>
        </button>
        {!closed.includes(year) && months.map(({month, days, count}) => {
          const key = year + month;
          const open = !closed.includes(key);
          return <div key={key}>
            <button className="month" onClick={() => toggle(key)} aria-expanded={open}>
              <Icon name="calendar" size={16}/>{Number(month)} 月
              {!open && count > 0 && <small>漏采 {count}</small>}
              <Icon name={open ? 'down' : 'next'} size={14}/>
            </button>
            {open && <div className="days">{days.map(w =>
              <button key={w.date} title={w.title + ' · ' + w.status}
                aria-current={page === 'weekly' && w.index === week ? 'date' : undefined}
                onClick={() => navigate('weekly', w.index)}>
                {w.short}
                {w.status === '漏采' ? <small>漏采</small> : <>
                  {w.status === '延迟采集' && <em>延迟</em>}
                  <span>{boards[w.index].length}</span>
                </>}
              </button>)}</div>}
          </div>;
        })}
      </div>)}
    </section>
  </aside>;
}

export function Gaps({ week, navigate }: {week?: number; navigate: Navigate}) {
  if (week === undefined) return <section className="gaps">
    {missed.map(w => <button key={w.date} onClick={() => navigate('weekly', w.index)}>
      <Icon name="warning"/><strong>{w.title}</strong><small>漏采</small>
      <span>查看详情</span><Icon name="next" size={16}/>
    </button>)}
  </section>;
  return <section className="empty gap">
    <Icon name="warning" size={32}/>
    <h3>本周漏采</h3>
    <p>计划于 {archive[week].title} 09:00 采集，未保存当周榜单。</p>
    <p>当前 GitHub 周榜无法还原这期记录。</p>
    <button onClick={() => navigate('missing')}>查看全部漏采日期<Icon name="next" size={15}/></button>
  </section>;
}
