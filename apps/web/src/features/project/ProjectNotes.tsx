import { useState } from 'react';
import {
  useQuery,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { notesService } from '../../services/notes';
import { ApiError, captureDataEpoch } from '../../services/http';
import type { RepositoryNote } from '../../services/contracts';
import {
  Button,
  State,
  Confirm,
  Pagination,
} from '../../shared/WeeklyUI';
import { beijingTime } from '../weekly/board';

const MAX_LENGTH = 10000;

export default function ProjectNotes({
  repositoryId,
}: {
  repositoryId: string;
}) {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [content, setContent] = useState('');
  const [editing, setEditing] = useState<RepositoryNote | null>(null);
  const [deleting, setDeleting] = useState<RepositoryNote | null>(null);
  const [preview, setPreview] = useState(false);

  const notes = useQuery({
    queryKey: ['repository-notes', repositoryId, page],
    queryFn: ({ signal }) => notesService.list(repositoryId, page, signal),
  });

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
            content.trim(),
            editing.revision,
          )
        : notesService.create(repositoryId, content.trim()),
    onMutate: () => captureDataEpoch(),
    onSuccess: async (_data, _vars, valid) => {
      if (!valid?.()) return;
      setContent('');
      setEditing(null);
      setPreview(false);
      if (!editing) setPage(1);
      await refresh();
    },
  });

  const remove = useMutation({
    mutationFn: (note: RepositoryNote) =>
      notesService.remove(repositoryId, note.id, note.revision),
    onMutate: () => captureDataEpoch(),
    onSuccess: async (_data, _vars, valid) => {
      if (!valid?.()) return;
      if (editing?.id === deleting?.id) {
        setEditing(null);
        setContent('');
        setPreview(false);
      }
      setDeleting(null);
      if ((notes.data?.items.length ?? 0) === 1 && page > 1) {
        setPage(page - 1);
      }
      await refresh();
    },
  });

  const trimmed = content.trim();
  const tooLong = content.length > MAX_LENGTH;
  const canSubmit =
    trimmed.length > 0 && !tooLong && !save.isPending;

  function startEdit(note: RepositoryNote) {
    setEditing(note);
    setContent(note.content);
    setPreview(false);
  }

  function cancelEdit() {
    setEditing(null);
    setContent('');
    setPreview(false);
  }

  return (
    <section className="gw-notes" aria-label="我的备注">
      <h2>我的备注</h2>
      <p className="caption">
        仅保存在本地，不会发送给 GitHub 或 AI 模型。
      </p>

      <div className="gw-notes-editor">
        <div className="gw-notes-toolbar">
          <div className="gw-note-actions">
            <Button
              aria-pressed={!preview}
              onClick={() => setPreview(false)}
            >
              编辑
            </Button>
            <Button
              aria-pressed={preview}
              onClick={() => setPreview(true)}
            >
              预览
            </Button>
          </div>
          <small>
            {content.length} / {MAX_LENGTH}
            {tooLong && ' · 超出长度限制'}
          </small>
        </div>

        {preview ? (
          <div className="gw-note-content">
            {trimmed ? (
              <Markdown
                remarkPlugins={[remarkGfm]}
                skipHtml
                components={{
                  img: () => null,
                  a: ({ href, children }) => (
                    <a
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {children}
                    </a>
                  ),
                }}
              >
                {content}
              </Markdown>
            ) : (
              <p className="caption">暂无内容</p>
            )}
          </div>
        ) : (
          <textarea
            aria-label="备注内容"
            placeholder="记录这个项目的个人笔记，支持 Markdown。"
            value={content}
            onChange={event => setContent(event.target.value)}
          />
        )}

        <div className="gw-note-actions">
          <Button
            disabled={!canSubmit}
            onClick={() => save.mutate()}
          >
            {save.isPending
              ? '保存中…'
              : editing
                ? '保存修改'
                : '添加备注'}
          </Button>
          {editing && (
            <Button
              disabled={save.isPending}
              onClick={cancelEdit}
            >
              取消
            </Button>
          )}
        </div>

        {save.isError && (
          <State
            kind="error"
            title={
              save.error instanceof ApiError &&
              save.error.status === 409
                ? '备注已被修改，请刷新后重试'
                : save.error.message
            }
          />
        )}
      </div>

      {notes.isPending ? (
        <State kind="loading" title="加载备注" />
      ) : notes.isError ? (
        <State
          kind="error"
          title={notes.error.message}
          retry={() => void notes.refetch()}
        />
      ) : notes.data.items.length === 0 ? (
        <State kind="empty" title="暂无备注" />
      ) : (
        <>
          <div className="gw-note-timeline">
            {notes.data.items.map(note => (
              <article className="gw-note-item" key={note.id}>
                <div className="gw-note-header">
                  <time dateTime={new Date(note.created_at).toISOString()}>
                    创建于 {beijingTime(note.created_at)}
                    {note.updated_at !== note.created_at &&
                      ` · 更新于 ${beijingTime(note.updated_at)}`}
                  </time>
                  <div className="gw-note-actions">
                    <Button
                      disabled={save.isPending}
                      onClick={() => startEdit(note)}
                    >
                      编辑
                    </Button>
                    <Button
                      disabled={remove.isPending}
                      onClick={() => setDeleting(note)}
                    >
                      删除
                    </Button>
                  </div>
                </div>
                <div className="gw-note-content">
                  <Markdown
                    remarkPlugins={[remarkGfm]}
                    skipHtml
                    components={{
                      img: () => null,
                      a: ({ href, children }) => (
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {children}
                        </a>
                      ),
                    }}
                  >
                    {note.content}
                  </Markdown>
                </div>
              </article>
            ))}
          </div>
          <Pagination
            page={notes.data.page}
            total={notes.data.total}
            size={notes.data.page_size}
            onChange={setPage}
          />
        </>
      )}

      {deleting && (
        <Confirm
          title="删除备注"
          busy={remove.isPending}
          onCancel={() => setDeleting(null)}
          onConfirm={() => remove.mutate(deleting)}
        >
          确定删除这条备注吗？此操作不可撤销。
          {remove.isError && (
            <p role="alert">{remove.error.message}</p>
          )}
        </Confirm>
      )}
    </section>
  );
}
