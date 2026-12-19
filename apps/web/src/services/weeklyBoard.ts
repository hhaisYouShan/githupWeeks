import { ApiError, request } from './generated/client';
import type { components, operations } from './generated/schema';

export type WeeklyQuery = NonNullable<operations['weekly']['parameters']['query']>;
export type Weekly = components['schemas']['Weekly'];
export type Overview = components['schemas']['CollectionOverview'];
export type ManualCollection = components['schemas']['ManualCollection'];

function withTimeout(signal: AbortSignal) {
  return AbortSignal.any([signal, AbortSignal.timeout(30_000)]);
}

export const weeklyBoard = {
  list: (query: WeeklyQuery, signal: AbortSignal) =>
    request('/api/v1/weekly', 'get', { query, signal: withTimeout(signal) }),
  periods: (signal: AbortSignal) =>
    request('/api/v1/periods', 'get', { signal: withTimeout(signal) }),
  overview: (signal: AbortSignal) =>
    request('/api/v1/collection/overview', 'get', { signal: withTimeout(signal) }),
  run: (body: ManualCollection) =>
    request('/api/v1/collection/run', 'post', { body, signal: AbortSignal.timeout(30_000) }),
};

export function requestError(error: Error) {
  if (error instanceof ApiError) {
    const payload = error.payload;
    if (payload && typeof payload === 'object' && 'error' in payload) {
      const detail = payload.error;
      if (detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string') {
        return detail.message;
      }
    }
    return '请求失败（' + error.status + '）';
  }
  return error.name === 'TimeoutError' ? '请求超时' : '请求失败，请检查本地服务';
}
