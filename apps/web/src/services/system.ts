import { requestEnvelope } from './http';

export interface SystemStatus {
  data_epoch: string | null;
  ready: boolean;
  maintenance_mode: boolean;
  maintenance_reason: string | null;
  active_restore_id: string | null;
  missing_credentials: string[];
}

export const systemService = {
  status: (signal?: AbortSignal) => requestEnvelope<SystemStatus>('/system/status', { signal }),
};
