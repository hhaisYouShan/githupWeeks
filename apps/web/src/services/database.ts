import { ApiError, fetchResponse, request, requestEnvelope } from './http';

export interface DatabaseInfo {
  schema_version: string | null;
  size_bytes: number | null;
  snapshot_count: number | null;
  repository_count: number | null;
  favorite_count: number | null;
  session_count: number | null;
}

export const databaseService = {
  info: (signal?: AbortSignal) => request<DatabaseInfo>('/system/database', { signal }),
  async exportBackup() {
    const response = await fetchResponse('/backup/export');
    if (!response.headers.get('Content-Type')?.toLowerCase().includes('application/zip')) {
      throw new ApiError(response.status, null, null, '备份响应不是 ZIP 文件');
    }
    const disposition = response.headers.get('Content-Disposition') ?? '';
    let name = disposition.match(/filename="([^"]+)"/i)?.[1] ??
      disposition.match(/filename=([^;]+)/i)?.[1]?.trim() ?? 'github-weekly-backup.zip';
    const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
    if (encoded) {
      try { name = decodeURIComponent(encoded); } catch { /* use fallback */ }
    }
    name = name.replace(/[\\/\x00-\x1f]/g, '_');
    return { blob: await response.blob(), name };
  },
  restore(file: File) {
    const body = new FormData();
    body.append('file', file);
    body.append('confirm', 'true');
    return requestEnvelope<unknown>('/backup/restore', { method: 'POST', body });
  },
};
