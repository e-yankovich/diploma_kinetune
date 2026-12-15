// Centralised HTTP client: every request goes through request(), which turns
// non-2xx responses into ApiError with the API's error code and message.
// apiGet() reads, apiPost() writes (JSON body).
import type { ApiErrorBody } from '../types/api';
import { logger } from '../utils/logger';

export const API_BASE = '/api/v1';

const STATUS_MESSAGE: Record<number, string> = {
  401: 'Please sign in to continue.',
  403: 'You do not have access to this resource.',
  404: 'The requested item was not found.',
  409: 'The change is not possible in the current state.',
  422: 'The request is not valid.',
  500: 'Something went wrong on the server. Please try again.',
  503: 'The service is temporarily unavailable. Please try again in a moment.',
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;

  constructor(status: number, code: string, message: string, requestId: string | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }

  /** Message for the user: the API message for 404/409/422, a generic one otherwise. */
  get userMessage(): string {
    if (this.status === 404 || this.status === 409 || this.status === 422) return this.message;
    return STATUS_MESSAGE[this.status] ?? STATUS_MESSAGE[500];
  }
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

/** POST with an optional JSON body (no body = an empty request, as the API allows). */
export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  return request<T>(`${API_BASE}${path}`, {
    method: 'POST',
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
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
    );
    logger.error('api error', {
      url,
      status: error.status,
      code: error.code,
      requestId: error.requestId,
    });
    throw error;
  }
  return (await response.json()) as T;
}
