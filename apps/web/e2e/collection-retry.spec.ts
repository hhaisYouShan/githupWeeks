import { expect, test } from '@playwright/test';

test('提交失败后重试复用幂等键', async ({ page }) => {
  const keys: string[] = [];
  let running = false;
  const period = { id: 'period-1', period_key: '2026-12-14', period_start_date: '2026-12-14', status: 'pending', snapshot_id: null, next_retry_at: null };
  const wrap = (data: unknown) => ({ data, data_epoch: null });
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace(/\/$/, '');
    if (path.endsWith('/system/status')) return route.fulfill({ json: wrap({ data_epoch: null, ready: true, maintenance_mode: false, maintenance_reason: null, active_restore_id: null, missing_credentials: [] }) });
    if (path.endsWith('/collection/run')) {
      keys.push(route.request().postDataJSON().idempotency_key);
      if (keys.length === 1) return route.fulfill({ status: 503, json: { error: { code: 'TEMPORARY', message: '临时故障' } } });
      running = true;
      return route.fulfill({ json: wrap({ task_id: 'task-1' }) });
    }
    if (path.endsWith('/collection/overview')) return route.fulfill({ json: wrap({ current_period: period, next_scheduled_at: null, last_collection: null, active_collection: running ? { id: 'task-1', period_id: 'period-1', status: 'running' } : null, manual_collection: { allowed: true, confirmation_required: false, message: null } }) });
    if (path.endsWith('/periods')) return route.fulfill({ json: wrap({ periods: [] }) });
    if (path.endsWith('/weekly')) return route.fulfill({ json: wrap({ display_period: period, snapshot: null, items: [], languages: [], counts: { all: 0, first: 0, continuous: 0, again: 0 }, previous_date: null, next_date: null }) });
    return route.fulfill({ status: 404, json: { error: { message: 'Unexpected API request: ' + path } } });
  });
  await page.goto('/');
  const panel = page.getByRole('region', { name: '当前采集状态' });
  const button = panel.getByRole('button', { name: '手动采集' });
  await expect(button).toBeEnabled();
  await button.click();
  await expect(panel.getByText('临时故障')).toBeVisible();
  await button.click();
  await expect.poll(() => keys.length).toBe(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  await expect(panel.getByText('采集中')).toBeVisible();
});

test('采集限制和替换运行任务的确认', async ({ page }) => {
  let allowed = false;
  const posts: { idempotency_key: string; replace_running_task_id?: string }[] = [];
  const period = { id: 'period-1', period_key: '2026-12-14', period_start_date: '2026-12-14', status: 'pending', snapshot_id: null, next_retry_at: null };
  const wrap = (data: unknown) => ({ data, data_epoch: null });
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace(/\/$/, '');
    if (path.endsWith('/system/status')) return route.fulfill({ json: wrap({ data_epoch: null, ready: true, maintenance_mode: false, maintenance_reason: null, active_restore_id: null, missing_credentials: [] }) });
    if (path.endsWith('/collection/run')) {
      posts.push(route.request().postDataJSON());
      return route.fulfill({ json: wrap({ task_id: 'new-task' }) });
    }
    if (path.endsWith('/collection/overview')) return route.fulfill({ json: wrap({ current_period: period, next_scheduled_at: null, last_collection: null, active_collection: { id: 'old-task', period_id: 'period-1', status: 'running' }, manual_collection: { allowed, confirmation_required: true, message: allowed ? null : '当前不允许采集' } }) });
    if (path.endsWith('/periods')) return route.fulfill({ json: wrap({ periods: [] }) });
    if (path.endsWith('/weekly')) return route.fulfill({ json: wrap({ display_period: period, snapshot: null, items: [], languages: [], counts: { all: 0, first: 0, continuous: 0, again: 0 }, previous_date: null, next_date: null }) });
    return route.fulfill({ status: 404, json: { error: { message: 'Unexpected API request: ' + path } } });
  });
  await page.goto('/');
  const panel = page.getByRole('region', { name: '当前采集状态' });
  const button = panel.getByRole('button', { name: '手动采集' });
  await expect(button).toBeDisabled();
  await expect(panel.getByText('当前不允许采集')).toBeVisible();
  expect(posts).toHaveLength(0);
  allowed = true;
  await page.reload();
  await expect(button).toBeEnabled();
  await button.click();
  const dialog = page.getByRole('dialog', { name: '确认重新采集' });
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button', { name: '取消' }).click();
  expect(posts).toHaveLength(0);
  await button.click();
  await dialog.getByRole('button', { name: '确认', exact: true }).click();
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0].replace_running_task_id).toBe('old-task');
  expect(posts[0].idempotency_key).toBeTruthy();
});
