/** V1 fetch transport. Generated path types are supplied by schema.d.ts. */
import type { paths } from './schema';

type Method = 'get' | 'post' | 'put' | 'delete' | 'patch';
type Operation<P extends keyof paths, M extends Method> = NonNullable<paths[P][M & keyof paths[P]]>;
type Params<O> = O extends { parameters: infer T } ? T : never;
type Param<O, K extends string> = K extends keyof Params<O> ? Params<O>[K] : never;
type Body<O> = O extends { requestBody: { content: infer C } }
  ? C extends { 'application/json': infer B } ? B : FormData : never;
type Success<O> = O extends { responses: infer R }
  ? { [K in keyof R]: K extends 200 | 201 | 202 ? R[K] extends { content: infer C }
      ? C extends { 'application/json': infer D } ? D : Blob : never : never }[keyof R] : never;
type RequiredField<K extends string, T> = [T] extends [never] ? { [P in K]?: never }
  : undefined extends T ? { [P in K]?: T } : { [P in K]: T };
type Options<O> = RequiredField<'path', Param<O, 'path'>> &
  RequiredField<'query', Param<O, 'query'>> & RequiredField<'body', Body<O>> & { signal?: AbortSignal };

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly payload: unknown,
    public readonly requestId: string | null) {
    super('API request failed: ' + status);
  }
}

export async function request<P extends keyof paths, M extends Method & keyof paths[P]>(
  path: P, method: M, options: Options<Operation<P, M>>,
): Promise<Success<Operation<P, M>>> {
  const opts = options as { path?: Record<string, unknown>; query?: Record<string, unknown>;
    body?: unknown; signal?: AbortSignal };
  const url = String(path).replace(/\{([^}]+)\}/g, (_, key: string) => {
    const value = opts.path?.[key];
    if (value == null) throw new Error('Missing path parameter: ' + key);
    return encodeURIComponent(String(value));
  });
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(opts.query ?? {})) {
    if (value != null) query.set(key, String(value));
  }
  const multipart = opts.body instanceof FormData;
  const response = await fetch(url + (query.size ? '?' + query : ''), {
    method: method.toUpperCase(), signal: opts.signal,
    headers: opts.body !== undefined && !multipart ? { 'Content-Type': 'application/json' } : undefined,
    body: opts.body === undefined ? undefined : multipart ? opts.body as FormData : JSON.stringify(opts.body),
  });
  const json = response.headers.get('content-type')?.includes('application/json');
  if (!response.ok) {
    const payload: unknown = json ? await response.json() : null;
    throw new ApiError(response.status, payload, response.headers.get('X-Request-ID'));
  }
  const binary = url.endsWith('/download') || url.endsWith('/data/export');
  return (json && !binary ? await response.json() : await response.blob()) as Success<Operation<P, M>>;
}
