import { useEffect, useRef, useState } from 'react';
import DOMPurify from 'dompurify';
import { GithubFilled } from '@ant-design/icons';
import { Icon, Logo, Metrics } from './Artwork';
import { Chat } from './Panel';
import { guides } from './readmeGuides';
import { boards, weeks, type Entry } from './weeklyData';

function Readme({ repo }: { repo: string }) {
  const content = useRef<HTMLDivElement>(null);
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<'loading' | 'ready' | 'offline'>('loading');
  const guide = guides[repo];

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 9000);
    const box = content.current!;
    let active = true;
    async function load() {
      setStatus('loading');
      const response = await fetch('https://api.github.com/repos/' + repo + '/readme', {
        headers: { Accept: 'application/vnd.github.html+json' },
        signal: controller.signal,
      });
      if (!response.ok || !response.headers.get('content-type')?.includes('html')) throw Error();
      const html = await response.text();
      if (!active) return;
      const doc = DOMPurify.sanitize(html, {
        RETURN_DOM_FRAGMENT: true,
        ALLOWED_TAGS: ['a','p','b','strong','i','em','del','h1','h2','h3','h4','h5','h6','blockquote',
          'ol','ul','li','hr','br','table','thead','tbody','tr','th','td','pre','code','kbd','details','summary','div','img'],
        ALLOWED_ATTR: ['href','src','alt','title','colspan','rowspan'],
        ALLOW_DATA_ATTR: false,
      });
      if (!doc?.textContent?.trim()) throw Error();
      for (const link of doc.querySelectorAll('a')) {
        const href = link.getAttribute('href');
        if (!href || !link.textContent?.trim() && !link.querySelector('img')) {
          link.replaceWith(...link.childNodes);
          continue;
        }
        const base = 'https://github.com/' + repo + (href.startsWith('#') ? '' : '/blob/HEAD/');
        link.href = new URL(href, base).href;
        if (!['http:', 'https:'].includes(link.protocol)) link.removeAttribute('href');
        link.target = '_blank';
        link.rel = 'noreferrer';
      }
      for (const img of doc.querySelectorAll('img')) {
        const src = new URL(img.getAttribute('src') || '', 'https://raw.githubusercontent.com/' + repo + '/HEAD/');
        if (src.protocol !== 'https:' || !/(^|\.)(github\.com|githubusercontent\.com)$/.test(src.hostname)) {
          img.remove();
          continue;
        }
        img.referrerPolicy = 'no-referrer';
        img.loading = 'lazy';
        img.src = src.href;
        img.onerror = () => img.remove();
      }
      box.replaceChildren(doc);
      setStatus('ready');
    }
    load().catch(() => { if (active) setStatus('offline'); }).finally(() => clearTimeout(timer));
    return () => { active = false; clearTimeout(timer); controller.abort(); };
  }, [repo, attempt]);

  return <>
    {status === 'loading' && <p role="status" className="loading">正在读取 GitHub README…</p>}
    {status === 'offline' && <div className="offline">
      <p>无法获取 GitHub README，以下为本地演示导读。<button onClick={() => setAttempt(n => n + 1)}>重试</button></p>
      <h2>{guide.title}</h2><p>{guide.intro}</p><h3>上手示例</h3>
      <ol>{guide.steps.map(step => <li key={step}>{step}</li>)}</ol>
    </div>}
    <div className="markdown" ref={content}/>
  </>;
}

export function Detail({ project, bookmark, week }: {
  project: Entry; bookmark: React.ReactNode; week: number;
}) {
  const [history, setHistory] = useState(false);
  const [owner, name] = project.repo.split('/');
  const url = 'https://github.com/' + project.repo;
  const [chat, setChat] = useState(true);

  return <main className={'project-page' + (chat ? '' : ' reading')}>
    <div className="project-content">
      <div className="detail-title">
        <Logo owner={owner}/>
        <div><span>{owner}</span><h1>{name}</h1></div>
        {bookmark}
        <a className="github-button" href={url} target="_blank" rel="noreferrer">
          <GithubFilled/> GitHub <Icon name="link" size={15}/>
        </a>
        {!chat && <button className="chat-button" onClick={() => setChat(true)}><Icon name="ai"/>AI 对话</button>}
      </div>
      <p>{project.description}</p>
      <Metrics project={project}/>
      <div className="doc-tabs">
        <button aria-pressed={!history} onClick={() => setHistory(false)}><Icon name="book"/>README</button>
        <button aria-pressed={history} onClick={() => setHistory(true)}><Icon name="history"/>上榜记录</button>
        {!history && <a href={url + '#readme'} target="_blank" rel="noreferrer">查看原文<Icon name="link" size={14}/></a>}
      </div>
      <div hidden={history}><Readme repo={project.repo}/></div>
      {history && <section className="history">
        {boards.map((board, i) => {
          const row = board.find(p => p.repo === project.repo);
          return row && <div className="snapshot" key={i}>
            {weeks[i]}{week === i && <small>当前查看</small>}
            <strong>#{row.rank}</strong><span className="gain">+{row.gain.toLocaleString('en-US')} Stars</span>
          </div>;
        })}
        <div className="hint">演示数据 · 仅显示已保存的上榜记录</div>
      </section>}
    </div>
    {chat && <aside className="companion">
      <div className="panel-header">
        <Icon name="ai" size={21}/><h2>AI 项目助手</h2>
        <button className="icon-button" aria-label="收起项目助手" title="收起项目助手" onClick={() => setChat(false)}><Icon name="close"/></button>
      </div>
      <Chat project={project}/>
    </aside>}
  </main>;
}
