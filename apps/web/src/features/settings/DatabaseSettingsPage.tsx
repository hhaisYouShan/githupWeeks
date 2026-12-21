import { useRef, useState, useSyncExternalStore } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { databaseService } from '../../services/database';
import { Button, Confirm, State } from '../../shared/WeeklyUI';

let restoreState: { pending: boolean; error: string } = { pending: false, error: '' };
const listeners = new Set<() => void>();
function publishRestore(pending: boolean, error = '') {
  restoreState = { pending, error };
  listeners.forEach(listener => listener());
}
function subscribeRestore(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
export function useRestoreState() {
  return useSyncExternalStore(subscribeRestore, () => restoreState);
}

export default function DatabaseSettingsPage() {
  const client = useQueryClient();
  const restore = useRestoreState();
  const info = useQuery({ queryKey: ['database'], queryFn: ({ signal }) => databaseService.info(signal) });
  const [file, setFile] = useState<File | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState<'export' | 'restore' | null>(null);
  const [error, setError] = useState('');
  const lock = useRef(false);
  async function run(kind: 'export' | 'restore') {
    if (restoreState.pending || lock.current || (kind === 'restore' && !file)) return;
    lock.current = true;
    setBusy(kind);
    setError('');
    try {
      if (kind === 'export') {
        const { blob, name } = await databaseService.exportBackup();
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = name;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else {
        publishRestore(true);
        void client.invalidateQueries({ queryKey: ['system-status'] });
        await databaseService.restore(file!);
        window.location.replace('/settings?tab=database');
      }
    } catch (e) {
      const message = e instanceof Error ? e.message : '操作失败';
      if (kind === 'restore') publishRestore(false, message);
      else setError(message);
      setConfirm(false);
      void client.invalidateQueries({ queryKey: ['system-status'] });
    } finally {
      lock.current = false;
      setBusy(null);
    }
  }
  return <section>
    <h2>数据库信息</h2>
    {info.isPending ? <State kind="loading" title="加载数据库信息" /> :
      info.isError ? <State kind="error" title={info.error.message} retry={() => void info.refetch()} /> :
      <dl>{[
        ['数据库版本', info.data.schema_version],
        ['数据库大小（字节）', info.data.size_bytes],
        ['榜单数量', info.data.snapshot_count],
        ['项目数量', info.data.repository_count],
        ['收藏数量', info.data.favorite_count],
        ['会话数量', info.data.session_count],
      ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value?.toLocaleString() ?? '—'}</dd></div>)}</dl>}
    <h2>备份导出</h2>
    <Button disabled={!!busy || restore.pending} onClick={() => void run('export')}>{busy === 'export' ? '正在导出' : '导出 ZIP 备份'}</Button>
    <h2>导入恢复</h2>
    <p>恢复将覆盖当前业务数据。请先导出当前备份，恢复期间系统可能进入维护模式。</p>
    <input aria-label="选择 ZIP 备份" type="file" accept=".zip,application/zip" disabled={!!busy || restore.pending} onChange={e => setFile(e.target.files?.[0] ?? null)} />
    <Button disabled={!file || !!busy || restore.pending} onClick={() => setConfirm(true)}>导入并恢复</Button>
    {confirm && <Confirm title="确认覆盖恢复" busy={busy === 'restore'} onCancel={() => setConfirm(false)} onConfirm={() => void run('restore')}>
      确认使用 {file?.name} 覆盖当前数据库？此操作将替换当前业务数据。
    </Confirm>}
    {busy === 'restore' && <p role="status">正在等待服务端恢复结果，请勿重复提交。</p>}
    {(error || restore.error) && <State kind="error" title={error || restore.error} />}
  </section>;
}
