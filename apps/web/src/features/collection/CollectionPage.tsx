import { label, Status, TaskProject } from './presentation';
import { beijingTime } from '../weekly/board';
import { Progress } from './presentation';
import { periodStatus } from '../weekly/board';
import { useState, useRef } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError, captureDataEpoch } from '../../services/http';
import { collectionService } from '../../services/collection';
import type {
  IntroductionWaitingCounts,
  IntroductionWaitingReason,
  TaskStatus,
  TaskType,
} from '../../services/contracts';
import { Button, State, Confirm, Pagination } from '../../shared/WeeklyUI';

const introductionWaitingLabels: Record<
  IntroductionWaitingReason,
  string
> = {
  MODEL_NOT_CONFIGURED: '等待配置 AI 模型',
  MODEL_UNAVAILABLE: '已选择的 AI 模型不可用',
  METADATA_PENDING: '等待项目资料或 README 采集完成',
  CHAT_IN_PROGRESS: '等待 AI 助手问答结束',
  SYSTEM_PAUSED: '系统已暂停任务执行',
  QUEUED: '正常排队中',
};

const introductionWaitingOrder: IntroductionWaitingReason[] = [
  'MODEL_NOT_CONFIGURED',
  'MODEL_UNAVAILABLE',
  'METADATA_PENDING',
  'CHAT_IN_PROGRESS',
  'SYSTEM_PAUSED',
  'QUEUED',
];

function IntroductionWaitingStatus({
  queued,
  reasons,
}: {
  queued: number;
  reasons?: IntroductionWaitingCounts;
}) {
  if (queued <= 0) return null;

  const counts = reasons ?? {};

  const visibleReasons = introductionWaitingOrder.filter(
    reason => (counts[reason] ?? 0) > 0,
  );

  const needsModel =
    (counts.MODEL_NOT_CONFIGURED ?? 0) > 0 ||
    (counts.MODEL_UNAVAILABLE ?? 0) > 0;

  const classified = visibleReasons.reduce(
    (total, reason) => total + (counts[reason] ?? 0),
    0,
  );

  return (
    <div
      className="gw-introduction-waiting"
      role="status"
      aria-live="polite"
    >
      {visibleReasons.map(reason => (
        <p key={reason}>
          {introductionWaitingLabels[reason]}
          {' · '}
          {counts[reason]} 个
        </p>
      ))}

      {classified < queued && (
        <p>其他等待任务 · {queued - classified} 个</p>
      )}

      {needsModel && (
        <p>
          <Link to="/settings?tab=models">
            前往配置 AI 模型
          </Link>
          ，保存可用模型后将自动继续生成。
        </p>
      )}
    </div>
  );
}

const statuses: TaskStatus[] = ['queued', 'running', 'succeeded', 'failed', 'cancelled', 'interrupted'];
const types: TaskType[] = [
  'collection',
  'metadata_refresh',
  'readme_refresh',
  'introduction_generate',
  'chat_generate',
  'backup',
  'restore',
];
export default function CollectionPage() {
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const requestedPage = Number(params.get('page') ?? '1');
  const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const status = statuses.find((s) => s === params.get('status'));
  const type = types.find((t) => t === params.get('type'));
  const [confirm, setConfirm] = useState(false);
  const confirmedTask = useRef<string | undefined>(undefined);
  const lock = useRef(false);
  const overview = useQuery({
    queryKey: ['collection', 'overview'],
    queryFn: ({ signal }) => collectionService.overview(signal),
  });
  const tasks = useQuery({
    queryKey: ['collection', 'tasks', page, type, status],
    queryFn: ({ signal }) => collectionService.tasks(page, type, status, signal),
    refetchInterval: 5000,
  });
  const action = useMutation({
    mutationFn: async (op: { kind: 'run' | 'metadata' | 'introductions'; key: string; task?: string }) =>
      op.kind === 'run' ? collectionService.run(op.key, op.task) : collectionService.retryBatch(op.kind, op.key),
    onMutate: () => captureDataEpoch(),
    onSettled: () => { lock.current = false; },
    onSuccess: (_data, _op, valid) => {
      if (!valid?.()) return;
      setConfirm(false);
      void client.invalidateQueries({ queryKey: ['collection'] });
    },
  });
  function submit(kind: 'run' | 'metadata' | 'introductions') {
    if (lock.current || action.isPending) return;
    const task = kind === 'run' ? overview.data?.active_collection?.id : undefined;
    const previous = action.variables;
    const key = action.error instanceof ApiError && action.error.status === 0 &&
      previous?.kind === kind && previous.task === task ? previous.key : crypto.randomUUID();
    lock.current = true;
    action.mutate({ kind, key, task });
  }
  const data = overview.data;
  return (
    <>
      <h1>采集管理</h1>
      {overview.isPending ? (
        <State kind="loading" title="加载采集状态" />
      ) : overview.isError ? (
        <State kind="error" title={overview.error.message} retry={() => void overview.refetch()} />
      ) : (
        data && (
          <section className="monitor gw-collection-monitor">
            <div className="summary gw-collection-summary">
              <div>
                <small>当前周期</small>
                <strong>{data.current_period?.period_start_date ?? '—'}</strong>
              </div>
              <div>
                <small>采集状态</small>
                <strong>{data.current_period ? periodStatus(data.current_period) : '—'}</strong>
              </div>
              <div>
                <small>剩余重试</small>
                <strong>{data.retry_remaining} 次</strong>
              </div>
              <div>
                <small>下次重试</small>
                <strong>{beijingTime(data.current_period?.next_retry_at ?? null)}</strong>
              </div>
              <div>
                <small>当前任务</small>
                <strong>{data.active_collection ? label(data.active_collection.status) : '无'}</strong>
              </div>
              <div>
                <Button
                  disabled={!data.manual_collection.allowed || action.isPending}
                  onClick={() =>
                    data.manual_collection.confirmation_required || data.active_collection
                      ? (confirmedTask.current = data.active_collection?.id, setConfirm(true))
                      : submit('run')
                  }
                >
                  手动采集
                </Button>
                <small>{data.manual_collection.message}</small>
              </div>
            </div>
            <div className="jobs gw-collection-jobs">
              <section>
                <Progress title="项目资料" counts={data.metadata} />
                <Button
                  disabled={!(data.metadata.failed || data.metadata.partial) || action.isPending}
                  onClick={() => submit('metadata')}
                >
                  重试失败资料
                </Button>
              </section>
              <section>
                <Progress title="中文介绍" counts={data.introductions} />
                <IntroductionWaitingStatus
                  queued={data.introductions.queued}
                  reasons={data.introduction_waiting_reasons}
                />
                <Button
                  disabled={!data.introductions.failed || action.isPending}
                  onClick={() => submit('introductions')}
                >
                  重试失败介绍
                </Button>
              </section>
            </div>
          </section>
        )
      )}
      {action.isError && <State kind="error" title={action.error.message} />}
      {action.isSuccess && <p role="status">任务已受理，请查看任务状态。</p>}
      {confirm && (
        <Confirm
          title="确认手动采集"
          busy={action.isPending}
          onCancel={() => setConfirm(false)}
          onConfirm={() => {
            if (!overview.isSuccess || !overview.data.manual_collection.allowed || action.isPending) {
              setConfirm(false);
              return;
            }
            if (confirmedTask.current !== overview.data.active_collection?.id) { setConfirm(false); return; }
            submit('run');
          }}
        >
          确认启动采集；如有在途任务，将请求服务端安全替换。
        </Confirm>
      )}
      <div className="gw-toolbar">
        <h2>任务列表</h2>
        <label>
          类型{' '}
          <select
            value={type ?? ''}
            onChange={(e) => setParams({ type: e.target.value, status: status ?? '' })}
          >
            <option value="">全部</option>
            {types.map((t) => (
              <option key={t} value={t}>
                {label(t)}
              </option>
            ))}
          </select>
        </label>
        <label>
          状态{' '}
          <select
            value={status ?? ''}
            onChange={(e) => setParams({ type: type ?? '', status: e.target.value })}
          >
            <option value="">全部</option>
            {statuses.map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {tasks.isPending ? (
        <State kind="loading" title="加载任务" />
      ) : tasks.isError ? (
        <State kind="error" title={tasks.error.message} retry={() => void tasks.refetch()} />
      ) : (
        <>
          {!tasks.data.items.length ? (
            <State kind="empty" title="暂无任务" />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>任务</th>
                    <th>状态</th>
                    <th>触发方式</th>
                    <th>开始时间</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.data.items.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <Link to={'/collection/' + t.id}>{label(t.task_type)}</Link>
                        <TaskProject fullName={t.repository_full_name} />
                      </td>
                      <td>
                        <Status value={t.status} />
                      </td>
                      <td>{label(t.trigger_type)}</td>
                      <td>{beijingTime(t.started_at ?? null)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination
            page={tasks.data.page}
            total={tasks.data.total}
            size={tasks.data.page_size}
            onChange={(p) =>
              setParams((old) => {
                const next = new URLSearchParams(old);
                next.set('page', String(p));
                return next;
              })
            }
          />
        </>
      )}
    </>
  );
}
