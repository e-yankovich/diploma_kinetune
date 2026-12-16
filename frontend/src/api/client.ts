// Centralised HTTP client: every request goes through request(), which turns
// non-2xx responses into ApiError with the API's error code and message.
// apiGet() reads; apiPost(), apiPut(), apiPatch(), apiDelete() write (JSON body,
// optional If-Match with the version the coach saw).
// The session is an HttpOnly cookie that the browser sends by itself (same
// origin); scripts never see the token. Any 401 tells the auth state through
// onUnauthorized(), which then sends the coach to the login page.
import type { ApiErrorBody } from '../types/api';
import { logger } from '../utils/logger';

export const API_BASE = '/api/v1';

const STATUS_MESSAGE: Record<number, string> = {
  401: 'Please sign in to continue.',
  403: 'You do not have access to this resource.',
  404: 'The requested item was not found.',
  409: 'The change is not possible in the current state.',
  412: 'The plan was changed meanwhile. The latest version is shown.',
  422: 'The request is not valid.',
  429: 'Too many requests. Please wait a moment and try again.',
  500: 'Something went wrong on the server. Please try again.',
  503: 'The service is temporarily unavailable. Please try again in a moment.',
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  /** one entry per invalid field (validation_error only) */
  readonly details: { location: string; message: string }[];

  constructor(
    status: number,
    code: string,
    message: string,
    requestId: string | null = null,
    details: { location: string; message: string }[] = [],
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }

  /** Message for the user: the API message for 404/409/422/429, a generic one otherwise. */
  get userMessage(): string {
    if ([404, 409, 422, 429].includes(this.status)) return this.message;
    return STATUS_MESSAGE[this.status] ?? STATUS_MESSAGE[500];
  }
}

type UnauthorizedListener = () => void;
let unauthorizedListener: UnauthorizedListener | null = null;

/**
 * Registers the function called when any request answers 401 (no session, an
 * expired one, or one ended by a password change). Returns the unregister function.
 */
export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListener = listener;
  return () => {
    if (unauthorizedListener === listener) unauthorizedListener = null;
  };
}

export type QueryParams = Record<string, string | number | boolean | undefined | null | ''>;

export function buildQuery(params: QueryParams): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : '';
}

export function apiGet<T>(path: string, params: QueryParams = {}): Promise<T> {
  return request<T>(`${API_BASE}${path}${buildQuery(params)}`, {
    headers: { Accept: 'application/json' },
  });
}

export interface WriteOptions {
  /** version of the resource the change is based on; a changed resource answers 412 */
  ifMatch?: string;
}

function write<T>(method: string, path: string, body: unknown, options: WriteOptions): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (options.ifMatch) headers['If-Match'] = `"${options.ifMatch}"`;
  return request<T>(`${API_BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/** POST with an optional JSON body (no body = an empty request, as the API allows). */
export function apiPost<T>(path: string, body?: unknown, options: WriteOptions = {}): Promise<T> {
  return write<T>('POST', path, body, options);
}

export function apiPut<T>(path: string, body: unknown, options: WriteOptions = {}): Promise<T> {
  return write<T>('PUT', path, body, options);
}

export function apiPatch<T>(path: string, body: unknown, options: WriteOptions = {}): Promise<T> {
  return write<T>('PATCH', path, body, options);
}

export function apiDelete<T>(path: string, options: WriteOptions = {}): Promise<T> {
  return write<T>('DELETE', path, undefined, options);
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (cause) {
    logger.error('network error', { url, cause: String(cause) });
    throw new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection.');
  }
  if (!response.ok) {
    let body: ApiErrorBody | null = null;
    try {
      body = (await response.json()) as ApiErrorBody;
    } catch {
      body = null;
    }
    const error = new ApiError(
      response.status,
      body?.error.code ?? 'http_error',
      body?.error.message ?? STATUS_MESSAGE[response.status] ?? response.statusText,
      body?.error.request_id ?? response.headers.get('X-Request-ID'),
      body?.error.details ?? [],
    );
    if (error.status === 401) unauthorizedListener?.();
    logger.error('api error', {
      url,
      status: error.status,
      code: error.code,
      requestId: error.requestId,
    });
    throw error;
  }
  // 204 No Content (e.g. DELETE /sessions/{id}) has no body
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
