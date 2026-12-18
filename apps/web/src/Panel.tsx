import { useEffect, useRef, useState } from 'react';
import { Icon, Logo } from './Artwork';
import type { Entry } from './weeklyData';

export type PanelState = { view: 'settings' } | { view: 'chat'; project: Entry };

export function Chat({ project }: { project: Entry }) {
  const storage = 'weekly.chat.' + project.repo;
  const [log, setLog] = useState<string[][]>(() => JSON.parse(localStorage.getItem(storage) || '[]'));
  const [question, setQuestion] = useState('');
  const messages = useRef<HTMLDivElement>(null);
  const prompts = ['这个项目做什么？', '技术上值得学什么？', '有什么产品机会？', '从哪里看源码？'];

  function ask(text: string) {
    if (!text.trim()) return;
    const reply = /源码|文件|代码/.test(text) ? '演示模式没有读取仓库文件。可以先从仓库的 README 了解使用流程，再对照项目目录。'
      : /产品|商业|创业|机会|灵感/.test(text) ? project.idea
      : /技术|实现|架构|学习|学什么|实践/.test(text) ? project.study
      : /介绍|做什么|用途|什么用|功能/.test(text) ? project.description
      : '当前使用示例回复，暂时不能回答自由提问。可以试试下方的快捷问题。';
    const next = [...log, [text.trim(), reply]];
    setLog(next);
    setQuestion('');
    localStorage.setItem(storage, JSON.stringify(next));
  }

  useEffect(() => {
    const box = messages.current!;
    box.scrollTop = box.scrollHeight;
  }, [log]);

  return <>
    <div className="chat-log" ref={messages} aria-live="polite">
      {!log.length && <div className="welcome">
        <Icon name="ai" size={32}/><h3>想了解这个项目的哪一面？</h3>
        <p>选择一个问题，试试项目对话。</p>
      </div>}
      {log.map(([q,a], i) => <div key={i}>
        <p className="bubble">{q}</p>
        <div className="answer"><Icon name="ai"/><div>{a}
          {/源码|文件|代码/.test(q) && <a href={'https://github.com/' + project.repo + '#readme'} target="_blank" rel="noreferrer">查看 README ↗</a>}
        </div></div>
      </div>)}
    </div>
    <div className="prompts">{prompts.map(q => <button key={q} onClick={() => ask(q)}>{q}</button>)}</div>
    <form onSubmit={e => { e.preventDefault(); ask(question); }}>
      <input placeholder="输入你的问题…" aria-label="输入你的问题" value={question} onChange={e => setQuestion(e.target.value)}/>
      <button aria-label="发送" disabled={!question.trim()}><Icon name="up"/></button>
    </form>
    <div className="hint">{localStorage.getItem('weekly.model') || 'Ollama'} · 演示回复，未连接模型</div>
  </>;
}

export function Panel({ state, close, detail, bookmark }: {
  state: PanelState; close: () => void; detail: (project: Entry) => void; bookmark: (repo: string) => React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [wide, setWide] = useState(false);
  const project = state.view === 'settings' ? null : state.project;

  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  return <dialog ref={ref} className={wide ? 'wide' : ''} aria-labelledby="panel-title"
    onCancel={close} onClick={e => { if (e.target === ref.current) close(); }}>
    <div className="panel">
      <div className="panel-header">
        <h2 id="panel-title">{!project ? '演示设置' : 'AI 对话'}</h2>
        {project && <button className="icon-button" aria-label={wide ? '缩小' : '展开'} onClick={() => setWide(!wide)}>
          <Icon name={wide ? 'shrink' : 'expand'}/>
        </button>}
        <button className="icon-button" aria-label="关闭" onClick={close}><Icon name="close" size={21}/></button>
      </div>
      {project ? <>
        <div className="panel-repo">
          <Logo owner={project.repo.split('/')[0]}/>
          <button onClick={() => detail(project)}>{project.repo}</button>
          {bookmark(project.repo)}
          <a className="icon-button" href={'https://github.com/' + project.repo} target="_blank"
            rel="noreferrer" aria-label="前往 GitHub"><Icon name="link"/></a>
        </div>
        <Chat project={project}/>
      </> : <div className="settings">
        <label>对话模型预览<select defaultValue={localStorage.getItem('weekly.model') || 'Ollama'}
          onChange={e => localStorage.setItem('weekly.model', e.target.value)}>
          <option>Ollama</option><option>DeepSeek</option></select></label>
        <section>榜单来源<span>GitHub Trending Weekly</span></section>
        <section>计划采集时间<span>每周一 09:00 · 北京时间</span></section>
        <p>当前为桌面演示版。榜单和对话使用样例数据，未启动采集任务，也不会请求模型。收藏和对话仅保存在此浏览器。</p>
      </div>}
    </div>
  </dialog>;
}
