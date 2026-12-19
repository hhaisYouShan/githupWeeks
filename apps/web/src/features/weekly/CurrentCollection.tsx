import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Button, Confirm, State } from '../../shared/WeeklyUI';
import { requestError, weeklyBoard, type Overview } from '../../services/weeklyBoard';
import { beijingTime, periodStatus } from './board';

const taskStates = {
  queued: '排队中', running: '采集中', succeeded: '采集成功',
  failed: '采集失败', cancelled: '已取消', interrupted: '已中断',
};

export function CurrentCollection({ overview, management }: { overview: Overview; management: boolean }) {
  const client = useQueryClient();
  const [confirmId, setConfirmId] = useState<string>();
  const run = useMutation({
    mutationFn: weeklyBoard.run,
    onSuccess: () => setConfirmId(undefined),
    onSettled: () => client.invalidateQueries({ queryKey: ['collection', 'overview'] }),
  });
  const { current_period: period, manual_collection: gate, active_collection: active, last_collection: last } = overview;
  if (!period) return <State kind="empty" title="尚无采集周期" />;
  const isCurrentTask = active && active.period_id === period.id;
  const state = period.next_retry_at !== null
    ? '等待重试 · ' + beijingTime(period.next_retry_at)
    : isCurrentTask ? taskStates[active.status] : periodStatus(period);
  const isUnavailable = !gate.allowed || (gate.confirmation_required && !isCurrentTask);
  function handleSubmit() {
    // 网络错误可能发生在受理后，重试同一操作必须复用幂等键。
    const previous = run.variables;
    const reuse = run.isError && previous !== undefined && previous.replace_running_task_id === confirmId;
    run.mutate(reuse ? previous : {
      idempotency_key: crypto.randomUUID(),
      replace_running_task_id: confirmId,
    });
  }
  const error = run.isError && <State kind="error" title={requestError(run.error)} />;
  return <section aria-label="当前采集状态">
    <p aria-live="polite">当前周期 {period.period_start_date} · {state}
      {!management && !period.snapshot_id && <> · <Link to="/collection">采集管理</Link></>}
    </p>
    {(management || !period.snapshot_id) && <>
      <p>下次计划 {beijingTime(overview.next_scheduled_at)}（北京时间）</p>
      {last && (management || last.period_id === period.id) && <p>
        最近任务 {taskStates[last.status]} · {beijingTime(last.finished_at ?? last.started_at ?? last.available_at)}
        {last.error_message && ' · ' + last.error_message}
      </p>}
      <Button disabled={isUnavailable || run.isPending}
        onClick={() => gate.confirmation_required ? setConfirmId(active?.id) : handleSubmit()}>
        {run.isPending ? '正在提交' : '手动采集'}
      </Button> {gate.message}
      {run.isSuccess && !period.snapshot_id && active && <span role="status"> 任务已受理</span>}
      {!confirmId && error}
      {confirmId && <Confirm title="确认重新采集" busy={run.isPending}
        onCancel={() => setConfirmId(undefined)} onConfirm={handleSubmit}>
        将停止当前任务并重新采集本周榜单。如果原任务已成功，系统会保留该榜单。
        {error}
      </Confirm>}
    </>}
    {management && <p><Link to="/">返回最近成功榜单</Link></p>}
  </section>;
}
