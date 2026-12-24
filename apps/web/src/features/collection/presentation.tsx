import { Link } from 'react-router-dom';
import type { WorkCounts } from '../../services/contracts';
const terms: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  succeeded: '已完成',
  failed: '失败',
  interrupted: '已中断',
  cancelled: '已取消',
  collection: '周榜采集',
  metadata_refresh: '项目资料更新',
  readme_refresh: 'README 更新',
  introduction_generate: '中文介绍生成',
  chat_generate: 'AI 问答',
  backup: '备份',
  restore: '恢复',
  manual: '手动触发',
  scheduled: '定时调度',
  automatic: '自动触发',
  retry: '重试',
  post_collection: '采集后自动执行',
  manual_retry: '手动重试',
  auto_retry: '自动重试',
  startup: '启动补采',
  pending: '待校验',
  passed: '通过',
  info: '信息',
  warning: '警告',
  error: '错误',
};
export const label = (key: string) => terms[key] ?? key;
export function Status({ value }: { value: string }) {
  return (
    <span className="pill" data-state={value}>
      {label(value)}
    </span>
  );
}
export function Progress({ title, counts }: { title: string; counts: WorkCounts }) {
  const { queued, running, succeeded, failed, partial = 0 } = counts;
  const total = queued + running + succeeded + failed + partial;
  return (
    <>
      <h3>
        {title}
        <small>
          成功 {succeeded} / {total}
        </small>
      </h3>
      <progress aria-label={title + '成功数'} max={total || 1} value={succeeded} />
      <p>
        等待 {queued}　运行中 {running}　部分成功 {partial}　失败 {failed}
      </p>
    </>
  );
}

export function TaskProject({ fullName }: { fullName?: string | null }) {
  const [owner, name] = fullName?.split('/') ?? [];
  if (!owner || !name) return null;
  return (
    <span style={{ overflowWrap: 'anywhere' }}>
      {' · '}
      <Link to={`/project/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`}
        title={fullName ?? undefined} aria-label={`查看项目 ${fullName}`}>{name}</Link>
    </span>
  );
}
