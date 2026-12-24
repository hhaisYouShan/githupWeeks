import type { CollectionOverview } from '../services/contracts';
import type { SystemStatus } from '../services/system';

export function statusInterval(system?: SystemStatus) {
  if (system?.active_restore_id) return 2_000;
  if (system?.maintenance_reason === 'DATABASE_RECOVERY_REQUIRED') return 30_000;
  if (!system?.ready || system.maintenance_mode) return 5_000;
  return 60_000;
}

export function overviewInterval(data: CollectionOverview | undefined, now: number, updatedAt = now): number | false {
  if (!data) return false;
  if (data.active_collection || [data.metadata, data.introductions].some(
    counts => counts.running > 0 || counts.queued > 0,
  )) return 5_000;

  // 空闲时仅在下一个业务时间点唤醒，给后端调度器留出领取任务的时间。
  const period = data.current_period;
  // 本周一 09:00 到下周一 00:00（北京时间）。
  const untilNextPeriod = (7 * 24 - 9) * 3_600_000;
  const deadlines = [
    data.next_scheduled_at,
    period?.next_retry_at,
    period?.status === 'pending' ? period.deadline_at : null,
    period?.scheduled_at != null ? period.scheduled_at + untilNextPeriod : null,
  ].filter((time): time is number => time != null && time + 1_000 > updatedAt);
  return deadlines.length ? Math.max(1_000, Math.min(...deadlines) + 1_000 - now) : false;
}
