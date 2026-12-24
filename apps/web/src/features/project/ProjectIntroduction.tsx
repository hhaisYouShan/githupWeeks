import type { ReactNode } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import type { Repository } from '../../services/contracts';
import { ApiError, captureDataEpoch } from '../../services/http';
import { weeklyService } from '../../services/weekly';
import { Button } from '../../shared/WeeklyUI';
import { beijingTime } from '../weekly/board';

export default function ProjectIntroduction({
  repository,
  compact = false,
  renderHeader,
}: {
  repository: Repository;
  compact?: boolean;
  renderHeader?: (action: ReactNode) => ReactNode;
}) {
  const client = useQueryClient();
  const generate = useMutation({
    mutationFn: () => weeklyService.regenerateIntroduction(repository.id),
    onMutate: () => captureDataEpoch(),
    onSettled: (_data, _error, _vars, valid) =>
      valid?.()
        ? Promise.all([
            client.invalidateQueries({ queryKey: ['collection', 'overview'] }),
            client.invalidateQueries({ queryKey: ['project'] }),
            client.invalidateQueries({ queryKey: ['repositories'] }),
          ])
        : undefined,
  });
  const { content, generated_at, generation_status, active_task_id, stale, error_code } =
    repository.introduction;
  const busy = generate.isPending || !!active_task_id;
  const needsModel =
    error_code === 'MODEL_NOT_CONFIGURED' ||
    (generate.error instanceof ApiError && generate.error.code === 'MODEL_NOT_CONFIGURED');
  const failed = generation_status === 'failed' || generation_status === 'interrupted';
  const status = busy
    ? generation_status === 'running'
      ? '正在生成中文介绍'
      : '等待生成中文介绍'
    : needsModel
      ? '未配置介绍模型'
      : failed
        ? content
          ? '生成失败，已保留上次介绍'
          : '介绍生成失败'
        : '';

  const showToolbar = renderHeader
    ? Boolean(stale || status || !compact)
    : !(compact && needsModel && !generate.isError);
  const action = needsModel ? (
    <Link to="/settings?tab=models">配置 AI 模型</Link>
  ) : (
    <Button disabled={busy} onClick={() => generate.mutate()}>
      {content ? '重新生成介绍' : failed ? '重试生成介绍' : '生成中文介绍'}
    </Button>
  );
  return (
    <>
      {renderHeader?.(action)}
      <section aria-label="项目介绍">
        {!compact && <h2>项目介绍</h2>}
        <p className="gw-intro-content">{content || repository.description || '暂无介绍'}</p>
        {showToolbar && (
          <div className="gw-toolbar">
            {!compact && content && generated_at && (
              <small>生成于 {beijingTime(generated_at)}</small>
            )}
            {stale && <span>待更新</span>}
            {status && <span role="status">{status}</span>}
            {!renderHeader && action}
          </div>
        )}
        {generate.isError && !needsModel && <p role="alert">{generate.error.message}</p>}
        {!compact && content && repository.description && <p>原文 · {repository.description}</p>}
      </section>
    </>
  );
}
