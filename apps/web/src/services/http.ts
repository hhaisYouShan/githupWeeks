import type { Envelope } from './contracts';

let epochRevision = 0;
let currentEpoch: string | null | undefined;
export function acceptDataEpoch(epoch: string | null | undefined) {
  if (currentEpoch !== epoch) {
    currentEpoch = epoch;
    epochRevision++;
  }
}

export function captureDataEpoch() {
  const revision = epochRevision;
  const epoch = currentEpoch;
  return (eventEpoch?: string | null) => revision === epochRevision &&
    (eventEpoch === undefined || epoch === undefined || eventEpoch === epoch);
}

type Query = Record<string, string | number | boolean | null | undefined>;
export interface RequestOptions {
  query?: Query;
  method?: 'GET' | 'PUT' | 'DELETE' | 'POST' | 'PATCH';
  signal?: AbortSignal;
  body?: unknown;
  timeoutMs?: number;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export class ApiError extends Error {
  readonly code: string;
  readonly details: unknown;
  readonly dataEpoch: string | null;
  constructor(public readonly status: number, public readonly payload: unknown,
    public readonly requestId: string | null = null, fallback?: string) {
    const error = isRecord(payload) && isRecord(payload.error) ? payload.error : null;
    super(typeof error?.message === 'string' ? error.message :
      fallback ?? (status === 501 ? '后端业务尚未实现' : '请求失败（' + status + '）'));
    this.name = 'ApiError';
    this.code = typeof error?.code === 'string' ? error.code : status === 0 ? 'NETWORK_ERROR' : 'HTTP_' + status;
    this.details = error?.details;
    this.dataEpoch = isRecord(payload) && typeof payload.data_epoch === 'string' ? payload.data_epoch : null;
  }
}

export async function fetchResponse(path: string, options: RequestOptions = {}): Promise<Response> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value != null) query.set(key, String(value));
  }
  const multipart = options.body instanceof FormData;
  const timeoutMs = options.timeoutMs ?? (path === '/backup/restore' || path === '/backup/export' ? 0 : 60000);
  const timeout = timeoutMs > 0 ? AbortSignal.timeout(timeoutMs) : undefined;
  const signal = timeout && options.signal ? AbortSignal.any([timeout, options.signal]) : timeout ?? options.signal;
  let response: Response;
  try {
    response = await fetch('/api/v1' + path + (query.size ? '?' + query : ''), {
      method: options.method ?? 'GET',
      signal,
      headers: options.body === undefined || multipart ? undefined : { 'Content-Type': 'application/json' },
      body: options.body === undefined ? undefined : multipart ? options.body as FormData : JSON.stringify(options.body),
    });
  } catch (error) {
    if (options.signal?.aborted || (error instanceof Error && error.name === 'AbortError')) throw error;
    throw new ApiError(0, null, null, timeout?.aborted ? '请求超时，请核对操作结果后重试' : '网络连接失败');
  }
  options.signal?.throwIfAborted();
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    options.signal?.throwIfAborted();
    throw new ApiError(response.status, payload, response.headers.get('X-Request-ID'));
  }
  return response;
}

export async function requestEnvelope<T>(path: string, options: RequestOptions = {}): Promise<Envelope<T>> {
  const revision = epochRevision;
  const expectedEpoch = currentEpoch;
  const exempt = path === '/system/status' || path === '/backup/restore';
  const response = await fetchResponse(path, options);
  const payload: unknown = await response.json().catch(() => null);
  if (options.signal?.aborted) throw options.signal.reason;
  if (!isRecord(payload) || !Object.prototype.hasOwnProperty.call(payload, 'data') ||
      (payload.data_epoch !== null && typeof payload.data_epoch !== 'string')) {
    throw new ApiError(response.status, { error: { code: 'INVALID_RESPONSE', message: '接口响应格式不正确' } },
      response.headers.get('X-Request-ID'));
  }
  if (!exempt && (revision !== epochRevision ||
      (expectedEpoch !== undefined && payload.data_epoch !== expectedEpoch))) {
    throw new ApiError(409, { error: { code: 'DATA_EPOCH_CHANGED', message: '系统数据已变化，请重新操作' } });
  }
  // The endpoint DTO is supplied by the service; this validates the transport envelope only.
  return { data: payload.data as T, data_epoch: payload.data_epoch };
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return (await requestEnvelope<T>(path, options)).data;
}

export async function download(path: string, options: RequestOptions = {}): Promise<Blob> {
  const blob = await (await fetchResponse(path, options)).blob();
  options.signal?.throwIfAborted();
  return blob;
}
