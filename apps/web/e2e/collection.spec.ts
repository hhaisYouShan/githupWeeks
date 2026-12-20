import { expect, test } from '@playwright/test';
test('采集完成后刷新当前榜单，历史榜单不显示采集面板', async ({ page }) => {
  let stage: 'empty' | 'running' | 'ready' = 'empty';
  let weeklyCalls = 0;
  let postedKey = '';
  let readmeStage = 'auto';
  const period = () => ({
    id: 'period-1', period_key: '2026-12-14', period_start_date: '2026-12-14',
    status: stage === 'ready' ? 'success_delayed' : 'pending',
    snapshot_id: stage === 'ready' ? 'snapshot-1' : null, next_retry_at: null,
  });
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace(/\/$/, '');
    const wrap = (data: unknown) => ({ data, data_epoch: null });
    if (path.endsWith('/system/status')) return route.fulfill({ json: wrap({ data_epoch: null, ready: true, maintenance_mode: false, maintenance_reason: null, active_restore_id: null, missing_credentials: [] }) });
    if (path.endsWith('/collection/run')) {
      postedKey = route.request().postDataJSON().idempotency_key;
      stage = 'running';
      return route.fulfill({ json: wrap({ task_id: 'task-1' }) });
    }
    if (path.endsWith('/collection/overview')) {
      return route.fulfill({ json: wrap({
        current_period: period(), next_scheduled_at: null, last_collection: null,
        active_collection: stage === 'running' ? { id: 'task-1', period_id: 'period-1', status: 'running' } : null,
        manual_collection: { allowed: true, confirmation_required: false, message: null },
      }) });
    }
    if (path.endsWith('/collection/live-preview')) {
      return route.fulfill({ json: wrap({
        source_url: 'https://github.com/trending?since=weekly', fetched_at: Date.now(), items: [],
      }) });
    }
    if (path.endsWith('/periods')) return route.fulfill({ json: wrap({ periods: [] }) });
    if (path.endsWith('/weekly')) {
      weeklyCalls++;
      const ready = stage === 'ready';
      return route.fulfill({ json: wrap({
        display_period: period(), snapshot: ready ? {
          project_count: 1, captured_at: Date.parse('2026-12-18T16:00:00Z'),
          committed_at: Date.parse('2026-12-18T16:00:03Z'),
        } : null,
        items: ready ? [{ id: 'repo-1', owner: 'demo', name: 'demo-project',
          description: 'fixture', introduction: { content: null }, language: 'TypeScript',
          appearance_status: 'first', metrics: { rank: 1, stars_total: 42, stars_period: 5 },
          availability: 'available', favorite: false }] : [],
        languages: ready ? [{ language: 'TypeScript', count: 1 }] : [], counts: { all: ready ? 1 : 0, first: ready ? 1 : 0, continuous: 0, again: 0 },
        previous_date: null, next_date: null,
      }) });
    }
    if (path.endsWith('/repositories/resolve')) {
      expect(new URL(route.request().url()).searchParams.get('period_date')).toBe('2026-12-14');
      return route.fulfill({ json: wrap({
        repository: { id: 'repo-1', name: 'demo-project', full_name: 'demo/demo-project',
          description: 'fixture', language: 'TypeScript', license: 'MIT', topics: ['demo'],
          metadata_updated_at: null, metrics: { stars_total: 42, forks_total: 0 },
          favorite: false, introduction: { content: null } },
        readme: { fetch_status: readmeStage === 'failed' ? 'failed' : 'succeeded',
          active_task_id: readmeStage === 'failed' ? null : readmeStage,
          manual_refresh_active: readmeStage === 'manual', branch: 'main', file_path: 'docs/README.md',
          content_version: 1, fetched_at: 1234567890000,
          markdown: '[文档](guide.md) [不安全](javascript:alert(1))\n\n|版本|\n|---|\n|v1|' },
        metadata_fields: [], metadata_refresh_active: false, chat_gate: { allowed: false, message: '不可用' },
      }) });
    }
    if (path.endsWith('/repo-1/readme/refresh')) {
      expect(route.request().postDataJSON().idempotency_key).toBeTruthy();
      readmeStage = 'manual';
      return route.fulfill({ status: 202, json: wrap({ task_id: 'manual', status: 'queued' }) });
    }
    if (path.endsWith('/history')) return route.fulfill({ json: wrap({ points: [] }) });
    if (path.endsWith('/sessions')) return route.fulfill({ json: wrap({ items: [], total: 0, page: 1 }) });
    return route.fulfill({ status: 404, json: { error: { message: 'Unexpected API request: ' + path } } });
  });
  await page.goto('/');
  await expect(page.getByText('暂无正式快照')).toBeVisible();
  await expect(page.getByText(/0 个项目/)).toHaveCount(0);
  const preview = page.getByRole('region', { name: 'GitHub 实时周榜预览' });
  await expect(preview).toBeVisible();
  const panel = page.getByRole('region', { name: '当前采集状态' });
  await panel.getByRole('button', { name: '手动采集' }).click();
  await expect(panel).toContainText('采集中');
  expect(postedKey).toBeTruthy();
  const before = weeklyCalls;
  stage = 'ready';
  await expect(page.getByText('demo-project', { exact: true })).toBeVisible({ timeout: 15000 });
  await expect(preview).toHaveCount(0);
  await expect(page.getByText(/延迟采集 · 1 个项目 · 采集于 2026-12-19 00:00:00/)).toBeVisible();
  await expect(page.getByRole('link',{ name: 'demo-project' })).toHaveAttribute(
    'href','/project/demo/demo-project?period_date=2026-12-14'
  );
  expect(weeklyCalls).toBeGreaterThan(before);
  await page.goto('/weekly/2026-12-14');
  await expect(page.getByRole('region', { name: '当前采集状态' })).toHaveCount(0);
  await page.getByRole('link', { name: 'demo-project' }).click();
  await expect(page).toHaveURL(/\/project\/demo\/demo-project\?period_date=2026-12-14/);
  await expect(page.getByRole('heading', { name: 'demo/demo-project' })).toBeVisible();
  await expect(page.getByText(/License MIT/)).toBeVisible();
  const readme = page.getByRole('region', { name: 'README' });
  await expect(readme.getByRole('link', { name: '文档' })).toHaveAttribute(
    'href', 'https://github.com/demo/demo-project/blob/main/docs/guide.md'
  );
  await expect(readme.getByRole('link', { name: '不安全' })).toHaveCount(0);
  const refresh = readme.getByRole('button', { name: '刷新 README' });
  await expect(readme).toContainText('自动获取中');
  await refresh.click();
  await expect(readme).toContainText('手动刷新中');
  await expect(refresh).toBeDisabled();
  readmeStage = 'failed';
  await expect(readme).toContainText('获取失败 · 历史缓存 v1');
  await expect(readme.getByRole('cell', { name: 'v1' })).toBeVisible();
  await expect(refresh).toBeEnabled();
});
