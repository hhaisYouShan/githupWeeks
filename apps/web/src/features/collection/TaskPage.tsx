import { label, Status, TaskProject } from './presentation';
import { beijingTime } from '../weekly/board';
import { useState, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiError, captureDataEpoch } from '../../services/http';
import { collectionService } from '../../services/collection';
import { Button, State, Confirm } from '../../shared/WeeklyUI';

export default function TaskPage() {
  const { runId: id = '' } = useParams();
  const client = useQueryClient();
  const [rawId, setRawId] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const confirmedTask = useRef<string | undefined>(undefined);
  const lock = useRef(false);
  const detail = useQuery({
    queryKey: ['collection', 'detail', id],
    queryFn: ({ signal }) => collectionService.detail(id, signal),
    refetchInterval: 5000,
  });
  const events = useInfiniteQuery({
    queryKey: ['collection', 'events', id],
    initialPageParam: undefined as number | undefined,
    queryFn: ({ pageParam, signal }) => collectionService.events(id, pageParam, signal),
    getNextPageParam: (last) => (last.has_more ? (last.next_cursor ?? undefined) : undefined),
  });
  const raw = useQuery({
    queryKey: ['collection', 'raw', id, rawId],
    enabled: !!rawId,
    queryFn: ({ signal }) => collectionService.raw(id, rawId!, signal),
  });
  const overview = useQuery({
    queryKey: ['collection', 'overview'],
    queryFn: ({ signal }) => collectionService.overview(signal),
  });
  const retry = useMutation({
    mutationFn: (op: { id: string; key: string; task?: string }) => collectionService.retry(op.id, op.key, op.task),
    onMutate: () => captureDataEpoch(),
    onSettled: () => { lock.current = false; },
    onSuccess: (_data, _op, valid) => {
      if (!valid?.()) return;
      setConfirm(false);
      void client.invalidateQueries({ queryKey: ['collection'] });
    },
  });
  function submit() {
    if (lock.current || retry.isPending || !detail.data?.task.retry.allowed) return;
    const task = detail.data.task.retry.confirmation_required ? overview.data?.active_collection?.id : undefined;
    const previous = retry.variables;
    const key = retry.error instanceof ApiError && retry.error.status === 0 &&
      previous?.id === id && previous.task === task ? previous.key : crypto.randomUUID();
    lock.current = true;
    retry.mutate({ id, key, task });
  }
  return (
    <>
      <Link to="/collection">返回采集管理</Link>
      <h1>任务详情</h1>
      {detail.isPending ? (
        <State kind="loading" title="加载详情" />
      ) : detail.isError ? (
        <State kind="error" title={detail.error.message} retry={() => void detail.refetch()} />
      ) : (
        <>
          <section className="task">
            <h2>
              {label(detail.data.task.task_type)}<TaskProject fullName={detail.data.task.repository_full_name} /> <Status value={detail.data.task.status} />
            </h2>
            <p>
              {label(detail.data.task.trigger_type)} · 开始 {beijingTime(detail.data.task.started_at ?? null)}{' '}
              · 结束 {beijingTime(detail.data.task.finished_at ?? null)}
            </p>
            <p>{detail.data.task.error_message}</p>
            {detail.data.task.error_code && <p>错误码：{detail.data.task.error_code}</p>}
            {detail.data.recovery_message && <p role="status">{detail.data.recovery_message}</p>}
            {detail.data.task.task_type === 'collection' && (
              <p>
                校验：{label(detail.data.validation_status)} · 原始 {detail.data.raw_item_count ?? '—'} · 解析{' '}
                {detail.data.parsed_item_count ?? '—'} · 去重 {detail.data.unique_item_count ?? '—'}
              </p>
            )}
            <Button
              disabled={
                !detail.data.task.retry.allowed ||
                retry.isPending ||
                (detail.data.task.retry.confirmation_required && !overview.isSuccess)
              }
              onClick={() =>
                detail.data.task.retry.confirmation_required ? (confirmedTask.current = overview.data?.active_collection?.id, setConfirm(true)) : submit()
              }
            >
              重试任务
            </Button>
            <p>{detail.data.task.retry.message}</p>
          </section>
          <h2>执行记录</h2>
          {!detail.data.attempts.length && <p>尚无执行记录</p>}
          {detail.data.attempts.map((a) => (
            <p key={a.id}>
              第 {a.attempt_no} 次 · <Status value={a.status} /> · {a.duration_ms ?? '—'} ms
              {' · 开始 '}{beijingTime(a.started_at)}{' · 结束 '}{beijingTime(a.finished_at)}
              {a.error_code && <> · {a.error_code}</>}
            </p>
          ))}
          {!!detail.data.raw_data_ids.length && <h2>原始数据</h2>}
          {detail.data.raw_data_ids.map((r) => (
            <Button key={r} onClick={() => setRawId(r)}>
              查看 {r}
            </Button>
          ))}
          {rawId &&
            (raw.isPending ? (
              <State kind="loading" title="加载原始数据" />
            ) : raw.isError ? (
              <State kind="error" title={raw.error.message} retry={() => void raw.refetch()} />
            ) : (
              <section>
                <Button onClick={() => setRawId(null)}>关闭</Button>
                <p>
                  {raw.data.http_status} · {raw.data.content_size} bytes
                </p>
                <pre>{raw.data.text}</pre>
              </section>
            ))}
        </>
      )}
      {retry.isError && <State kind="error" title={retry.error.message} />}
      {retry.isSuccess && (
        <p role="status">
          重试已受理：<Link to={'/collection/' + retry.data.task_id}>查看任务</Link>
        </p>
      )}
      {confirm && (
        <Confirm
          title="确认重试"
          busy={retry.isPending}
          onCancel={() => setConfirm(false)}
          onConfirm={() => {
            if (!detail.isSuccess || !detail.data.task.retry.allowed || retry.isPending ||
                (detail.data.task.retry.confirmation_required && !overview.isSuccess)) {
              setConfirm(false);
              return;
            }
            if (confirmedTask.current !== overview.data?.active_collection?.id) { setConfirm(false); return; }
            submit();
          }}
        >
          确认重试失败任务。
        </Confirm>
      )}
      <div className="gw-toolbar">
        <h2>任务日志</h2>
        <Button onClick={() => void events.refetch()}>刷新日志</Button>
      </div>
      {events.isPending ? (
        <State kind="loading" title="加载日志" />
      ) : events.isError ? (
        <State kind="error" title={events.error.message} retry={() => void events.refetch()} />
      ) : (
        <>
          {!events.data.pages.some((p) => p.items.length) && <p>暂无日志</p>}
          {events.data.pages
            .flatMap((p) => p.items)
            .map((e) => (
              <p key={e.id}>
                <small>
                  {beijingTime(e.created_at)} · {label(e.level)}
                </small>{' '}
                · {e.message}
              </p>
            ))}
          {events.hasNextPage && (
            <Button disabled={events.isFetchingNextPage} onClick={() => void events.fetchNextPage()}>
              加载更多日志
            </Button>
          )}
        </>
      )}
    </>
  );
}
