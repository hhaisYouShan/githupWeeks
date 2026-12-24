import { useLayoutEffect, useRef, useState } from 'react';
import NoteBody from './NoteBody';
import type { RepositoryNote } from '../../services/contracts';
import { beijingTime } from '../weekly/board';

export function noteName(note: RepositoryNote) {
  return (
    note.title ||
    note.content
      .trim()
      .split('\n')[0]
      .replace(/^#+\s*/, '')
      .slice(0, 48) ||
    '未命名备注'
  );
}

export function NoteReader({
  note,
  showOutline,
}: {
  note: RepositoryNote;
  showOutline: boolean;
}) {
  const reader = useRef<HTMLElement>(null);
  const [headings, setHeadings] = useState<HTMLElement[]>([]);
  const [current, setCurrent] = useState(-1);
  const [expanded, setExpanded] = useState(false);
  useLayoutEffect(() => {
    const el = reader.current!;
    const items = Array.from(
      el.querySelectorAll<HTMLElement>(
        '.gw-note-content :is(h1,h2,h3,h4,h5,h6)',
      ),
    );
    setHeadings(items);
    const key = 'ghw:reading:' + note.id + ':' + note.revision;
    // 以正文块为锚点，避免前面的 Mermaid 占位高度改变后跳到其他章节。
    const blocks = Array.from(
      el.querySelectorAll<HTMLElement>('.gw-note-content > *'),
    );
    const relativeTop = (block: HTMLElement) =>
      block.getBoundingClientRect().top - el.getBoundingClientRect().top;
    try {
      const saved = JSON.parse(localStorage.getItem(key) || 'null');
      if (saved && blocks[saved.index] && el.clientHeight) {
        el.scrollTop += relativeTop(blocks[saved.index]) - saved.offset;
      } else el.scrollTop = Number(saved?.top ?? saved) || 0;
    } catch {}
    let timer: number | undefined;
    function remember() {
      if (el.closest('[hidden]')) return;
      let low = 0,
        high = blocks.length;
      while (low < high) {
        const mid = Math.floor((low + high) / 2);
        if (relativeTop(blocks[mid]) <= 0) low = mid + 1;
        else high = mid;
      }
      const index = low - 1;
      const offset = index >= 0 ? relativeTop(blocks[index]) : 0;
      try {
        localStorage.setItem(
          key,
          JSON.stringify({ top: el.scrollTop, index, offset }),
        );
      } catch {}
    }
    function track() {
      const top = el.getBoundingClientRect().top + 30;
      let index = -1;
      for (const h of items) {
        if (h.getBoundingClientRect().top > top) break;
        index++;
      }
      setCurrent(index);
      window.clearTimeout(timer);
      timer = window.setTimeout(remember, 200);
    }
    el.addEventListener('scroll', track);
    track();
    return () => {
      el.removeEventListener('scroll', track);
      window.clearTimeout(timer);
      remember();
    };
  }, [note.id, note.revision]);
  useLayoutEffect(() => {
    const list = reader.current?.nextElementSibling;
    const item = list?.querySelector<HTMLElement>('[aria-current]');
    if (
      item &&
      list &&
      (item.offsetTop < list.scrollTop ||
        item.offsetTop + item.offsetHeight > list.scrollTop + list.clientHeight)
    )
      list.scrollTop = item.offsetTop - list.clientHeight / 3;
  }, [current, headings, showOutline]);
  const base = Math.min(...headings.map((h) => Number(h.tagName[1])));
  return (
    <>
      <article
        className="gw-reader"
        ref={reader}
        tabIndex={0}
        aria-label="备注正文"
      >
        <h2>{noteName(note)}</h2>
        <small>
          {Array.from(note.content).length.toLocaleString()} 字 · 更新于{' '}
          {beijingTime(note.updated_at)}
        </small>
        <div className="gw-note-content">
          <NoteBody text={note.content} />
        </div>
      </article>
      <nav
        className={'gw-outline' + (expanded ? ' is-expanded' : '')}
        id="note-outline"
        hidden={!showOutline}
        aria-label="本文目录"
      >
        <b>本文目录</b>
        <button
          type="button"
          className="gw-outline-toggle"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          本文目录 · {headings.length} {expanded ? '收起' : '展开'}
        </button>
        {!headings.length && <small>正文暂无章节标题</small>}
        {headings.map((heading, index) => (
          <button
            type="button"
            key={index}
            className="gw-outline-item"
            style={{
              paddingInlineStart: 10 + (Number(heading.tagName[1]) - base) * 12,
            }}
            aria-current={index === current ? 'location' : undefined}
            onClick={() => {
              const el = reader.current!;
              el.scrollTop +=
                heading.getBoundingClientRect().top -
                el.getBoundingClientRect().top -
                12;
              setExpanded(false);
              el.focus({ preventScroll: true });
            }}
          >
            {heading.textContent}
          </button>
        ))}
      </nav>
    </>
  );
}
