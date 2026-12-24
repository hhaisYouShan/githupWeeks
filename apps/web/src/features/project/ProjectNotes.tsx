import { clipboardMarkdown } from './notePaste';
import NoteBody from './NoteBody';
import { useRef, useState, useDeferredValue, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { notesService } from '../../services/notes';
import { ApiError, captureDataEpoch } from '../../services/http';
import type { RepositoryNote } from '../../services/contracts';
import { Button, State, Confirm } from '../../shared/WeeklyUI';
import { NoteReader, noteName } from './NoteReader';

const MAX_LENGTH = 50_000;
const TITLE_LIMIT = 120;

function exportNote(note: RepositoryNote) {
  const url = URL.createObjectURL(
    new Blob([note.content], { type: 'text/markdown;charset=utf-8' }),
  );
  const link = document.createElement('a');
  link.href = url;
  link.download =
    (note.title || '项目备注').replace(/[\\/:*?"<>|]/g, '_') + '.md';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ProjectNotes({
  repositoryId,
}: {
  repositoryId: string;
}) {
  const client = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const [importError, setImportError] = useState('');

  function insert(textarea: HTMLTextAreaElement, text: string) {
    textarea.setRangeText(
      text,
      textarea.selectionStart,
      textarea.selectionEnd,
      'end',
    );
    setContent(textarea.value);
    textarea.focus();
    setImportError('');
  }

  async function importFile(file: File) {
    const target = editor.current;
    if (!target) return;
    if (
      !/\.(md|markdown)$/i.test(file.name) ||
      file.size > MAX_LENGTH * 4 + 3
    ) {
      setImportError('请选择不超过 50,000 字的 .md 或 .markdown 文件');
      return;
    }
    const before = target.value;
    try {
      const text = new TextDecoder('utf-8', { fatal: true }).decode(
        await file.arrayBuffer(),
      );
      if (
        target !== editor.current ||
        target.disabled ||
        target.value !== before
      )
        return;
      if (!text.trim() || text.includes('\0')) throw new Error();
      const combined = before.trim() ? before + '\n\n' + text : text;
      if (Array.from(combined).length > MAX_LENGTH) {
        setImportError('导入后正文将超过 50,000 字，已保留原内容');
        return;
      }
      setContent(combined);
      setImportError('');
      target.focus();
    } catch {
      setImportError('无法读取文件，请使用非空的 UTF-8 Markdown 文件');
    }
  }

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [editing, setEditing] = useState<RepositoryNote | null>(null);
  const [deleting, setDeleting] = useState<RepositoryNote | null>(null);
  const [writing, setWriting] = useState(false);
  const [immersive, setImmersive] = useState(false);
  const [search, setSearch] = useState('');
  const [discard, setDiscard] = useState(false);
  const [dragOver, setDragOver] = useState('');
  const [storageError, setStorageError] = useState(false);
  const preview = useDeferredValue(content);
  const prefix = 'ghw:notes:' + repositoryId;
  const [panels, setPanels] = useState(() => {
    try {
      const saved = JSON.parse(
        localStorage.getItem(prefix + ':panels') || '{}',
      );
      return { index: saved.index !== false, outline: saved.outline !== false };
    } catch {
      return { index: true, outline: true };
    }
  });
  function togglePanel(key: 'index' | 'outline') {
    const next = { ...panels, [key]: !panels[key] };
    setPanels(next);
    try {
      localStorage.setItem(prefix + ':panels', JSON.stringify(next));
    } catch {
      setStorageError(true);
    }
  }
  const [selected, setSelected] = useState(() => {
    try {
      return localStorage.getItem(prefix + ':active');
    } catch {
      return null;
    }
  });
  const [order, setOrder] = useState<string[]>(() => {
    try {
      const ids = JSON.parse(localStorage.getItem(prefix + ':order') || '[]');
      return Array.isArray(ids) ? ids : [];
    } catch {
      return [];
    }
  });
  const dirty =
    writing &&
    (title !== (editing?.title ?? '') || content !== (editing?.content ?? ''));
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (
        e.key === 'Escape' &&
        !e.isComposing &&
        !document.querySelector(
          'dialog[open],.gw-chat-launcher[aria-expanded="true"]',
        )
      )
        setImmersive(false);
    }
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    if (immersive) window.addEventListener('keydown', escape);
    if (dirty) window.addEventListener('beforeunload', warn);
    return () => {
      window.removeEventListener('keydown', escape);
      window.removeEventListener('beforeunload', warn);
    };
  }, [immersive, dirty]);
  const notes = useQuery({
    queryKey: ['repository-notes', repositoryId, 'reader'],
    queryFn: async ({ signal }) => {
      const first = await notesService.list(repositoryId, 1, signal);
      const rows = new Map(first.items.map((note) => [note.id, note]));
      for (let page = 2; page <= first.total_pages; page++) {
        const next = await notesService.list(repositoryId, page, signal);
        next.items.forEach((note) => rows.set(note.id, note));
      }
      return [...rows.values()];
    },
  });
  const positions = new Map(order.map((id, index) => [id, index]));
  const sorted = [...(notes.data ?? [])].sort(
    (a, b) => (positions.get(a.id) ?? -1) - (positions.get(b.id) ?? -1),
  );
  const active = sorted.find((n) => n.id === selected) ?? sorted[0];
  const filtered = sorted.filter((n) =>
    noteName(n).toLowerCase().includes(search.trim().toLowerCase()),
  );
  function choose(id: string) {
    setSelected(id);
    try {
      localStorage.setItem(prefix + ':active', id);
    } catch {
      setStorageError(true);
    }
  }
  function move(id: string, target: string) {
    const ids = sorted.map((n) => n.id);
    const from = ids.indexOf(id),
      to = ids.indexOf(target);
    if (from < 0 || to < 0 || from === to) return;
    ids.splice(from, 1);
    ids.splice(to, 0, id);
    setOrder(ids);
    try {
      localStorage.setItem(prefix + ':order', JSON.stringify(ids));
    } catch {
      setStorageError(true);
    }
  }

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({
        queryKey: ['repository-notes', repositoryId],
      }),
      client.invalidateQueries({ queryKey: ['project'] }),
      client.invalidateQueries({ queryKey: ['repositories'] }),
    ]);
  };

  const save = useMutation({
    mutationFn: () =>
      editing
        ? notesService.update(
            repositoryId,
            editing.id,
            content,
            title.trim(),
            editing.revision,
          )
        : notesService.create(repositoryId, content, title.trim()),
    onMutate: () => captureDataEpoch(),
    onSuccess: async (_data, _vars, valid) => {
      if (!valid?.()) return;
      setTitle('');
      setContent('');
      setEditing(null);
      setWriting(false);
      setSearch('');
      choose(_data.id);
      await refresh();
    },
  });

  const remove = useMutation({
    mutationFn: (note: RepositoryNote) =>
      notesService.remove(repositoryId, note.id, note.revision),
    onMutate: () => captureDataEpoch(),
    onSuccess: async (_data, _vars, valid) => {
      if (!valid?.()) return;
      setDeleting(null);
      const next = sorted.find((note) => note.id !== _vars.id);
      if (next) choose(next.id);
      await refresh();
    },
  });

  const trimmed = content.trim();
  const length = Array.from(content).length;
  const tooLong = length > MAX_LENGTH;
  const titleTooLong = Array.from(title).length > TITLE_LIMIT;
  const canSubmit =
    trimmed.length > 0 && !tooLong && !titleTooLong && !save.isPending;

  function startEdit(note: RepositoryNote | null) {
    save.reset();
    setImportError('');
    setEditing(note);
    setTitle(note?.title ?? '');
    setContent(note?.content ?? '');
    setWriting(true);
  }
  function cancelEdit() {
    setDiscard(false);
    setWriting(false);
    setEditing(null);
    setTitle('');
    setContent('');
  }

  return (
    <section
      className={'gw-notes' + (immersive ? ' is-immersive' : '')}
      aria-label="我的备注"
    >
      <div className="gw-notes-toolbar">
        <div className="gw-note-actions">
          <strong>
            {writing
              ? editing
                ? '编辑备注'
                : '新建备注'
              : '我的备注 · ' + sorted.length}
          </strong>
          <small>仅保存在本地</small>
          {!writing && active && (
            <>
              <Button
                aria-expanded={panels.index}
                aria-controls="note-index"
                onClick={() => togglePanel('index')}
              >
                {panels.index ? '隐藏' : '显示'}备注目录
              </Button>
              <Button
                aria-expanded={panels.outline}
                aria-controls="note-outline"
                onClick={() => togglePanel('outline')}
              >
                {panels.outline ? '隐藏' : '显示'}本文目录
              </Button>
            </>
          )}
        </div>
        <div className="gw-note-actions">
          {writing ? (
            <>
              <Button
                disabled={save.isPending}
                onClick={() => fileInput.current?.click()}
              >
                {content.trim() ? '追加 Markdown' : '导入 Markdown'}
              </Button>
              <input
                hidden
                type="file"
                ref={fileInput}
                accept=".md,.markdown"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  event.target.value = '';
                  if (file) void importFile(file);
                }}
              />

              <Button
                disabled={save.isPending}
                onClick={() => (dirty ? setDiscard(true) : cancelEdit())}
              >
                取消
              </Button>
              <Button
                className="gw-note-primary"
                disabled={!canSubmit}
                onClick={() => save.mutate()}
              >
                {save.isPending ? '保存中…' : '保存备注'}
              </Button>
            </>
          ) : (
            <>
              <Button
                className="gw-note-primary"
                onClick={() => startEdit(null)}
              >
                ＋ 新建备注
              </Button>
              {active && (
                <>
                  <Button onClick={() => startEdit(active)}>编辑</Button>
                  <Button onClick={() => exportNote(active)}>
                    导出 Markdown
                  </Button>
                  <Button onClick={() => setDeleting(active)}>删除</Button>
                </>
              )}
            </>
          )}
          <Button
            aria-pressed={immersive}
            onClick={() => setImmersive(!immersive)}
          >
            {immersive ? '退出沉浸' : '沉浸模式'}
          </Button>
        </div>
      </div>
      {storageError && (
        <small role="alert">浏览器无法保存阅读偏好，当前排序仅本次有效。</small>
      )}
      {writing ? (
        <div className="gw-notes-editor">
          {importError && <small role="alert">{importError}</small>}

          <input
            className="gw-note-title-input"
            aria-label="备注标题"
            aria-invalid={titleTooLong}
            placeholder={`备注标题（选填，最多 ${TITLE_LIMIT} 字）`}
            value={title}
            disabled={save.isPending}
            onChange={(event) => setTitle(event.target.value)}
          />

          <div className="gw-notes-toolbar">
            <small>
              Markdown · {length} / {MAX_LENGTH}
              {tooLong && ' · 超出长度限制'}
            </small>
            <small>实时预览</small>
          </div>
          {titleTooLong && (
            <small role="alert">标题不能超过 {TITLE_LIMIT} 字</small>
          )}
          {save.isError && (
            <State
              kind="error"
              title={
                save.error instanceof ApiError && save.error.status === 409
                  ? '备注已被修改，请核对内容后重试'
                  : save.error.message
              }
            />
          )}
          <div className="gw-note-split">
            <textarea
              ref={editor}
              aria-label="备注内容"
              onPaste={(event) => {
                const data = event.clipboardData;
                const plain = data.getData('text/plain');
                let text: string;
                try {
                  text = clipboardMarkdown(
                    plain,
                    data.getData('text/html'),
                    data.getData('text/markdown'),
                  );
                } catch {
                  setImportError('富文本转换失败，已按纯文本粘贴');
                  return;
                }
                if (!text || text === plain) return;
                event.preventDefault();
                insert(event.currentTarget, text);
              }}
              disabled={save.isPending}
              placeholder="记录这个项目的个人笔记，支持 Markdown。"
              value={content}
              onChange={(event) => setContent(event.target.value)}
            />

            <div className="gw-note-content" aria-label="实时预览">
              {title.trim() && <h2>{title.trim()}</h2>}
              {preview.trim() ? (
                <NoteBody text={preview} />
              ) : (
                <small>在编辑区输入 Markdown 或粘贴 ChatGPT 回答</small>
              )}
            </div>
          </div>
        </div>
      ) : notes.isPending ? (
        <State kind="loading" title="加载备注" />
      ) : notes.isError ? (
        <State
          kind="error"
          title={notes.error.message}
          retry={() => void notes.refetch()}
        />
      ) : !active ? (
        <State kind="empty" title="暂无备注，点击「新建备注」开始记录" />
      ) : (
        <div
          className="gw-note-workspace"
          data-index={panels.index}
          data-outline={panels.outline}
        >
          <nav
            id="note-index"
            hidden={!panels.index}
            className="gw-note-index"
            aria-label="备注列表"
          >
            <input
              type="search"
              placeholder="搜索备注标题"
              aria-label="搜索备注标题"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {!filtered.length && <small>没有匹配的备注</small>}
            {filtered.map((note, index) => (
              <button
                type="button"
                key={note.id}
                className="gw-index-item"
                aria-current={active.id === note.id ? 'page' : undefined}
                data-drop={dragOver === note.id}
                draggable={!search.trim()}
                title={noteName(note)}
                onClick={() => choose(note.id)}
                onKeyDown={(e) => {
                  if (
                    !e.altKey ||
                    search.trim() ||
                    !['ArrowUp', 'ArrowDown'].includes(e.key)
                  )
                    return;
                  e.preventDefault();
                  const other =
                    filtered[index + (e.key === 'ArrowUp' ? -1 : 1)];
                  if (other) move(note.id, other.id);
                }}
                onDragStart={(e) => {
                  e.dataTransfer.setData('application/x-note-id', note.id);
                  e.dataTransfer.effectAllowed = 'move';
                }}
                onDragOver={(e) => {
                  if (
                    !search.trim() &&
                    e.dataTransfer.types.includes('application/x-note-id')
                  ) {
                    e.preventDefault();
                    setDragOver(note.id);
                  }
                }}
                onDragEnd={() => setDragOver('')}
                onDrop={(e) => {
                  e.preventDefault();
                  if (!search.trim())
                    move(
                      e.dataTransfer.getData('application/x-note-id'),
                      note.id,
                    );
                  setDragOver('');
                }}
              >
                {!search.trim() && <span aria-hidden="true">⠿</span>}
                <span className="gw-index-label">{noteName(note)}</span>
              </button>
            ))}
            {!search.trim() && sorted.length > 1 && (
              <small>拖动排序 · Alt + ↑ / ↓</small>
            )}
          </nav>
          <NoteReader
            key={active.id}
            note={active}
            showOutline={panels.outline}
          />
        </div>
      )}
      {discard && (
        <Confirm
          title="放弃本次修改？"
          busy={false}
          onCancel={() => setDiscard(false)}
          onConfirm={cancelEdit}
        >
          尚未保存的内容将丢失。
        </Confirm>
      )}
      {deleting && (
        <Confirm
          title="删除备注"
          busy={remove.isPending}
          onCancel={() => setDeleting(null)}
          onConfirm={() => remove.mutate(deleting)}
        >
          确定删除这条备注吗？此操作不可撤销。
          {remove.isError && <p role="alert">{remove.error.message}</p>}
        </Confirm>
      )}
    </section>
  );
}
