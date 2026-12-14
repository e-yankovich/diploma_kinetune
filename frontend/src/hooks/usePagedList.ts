// Loads a paginated list page by page: the first page when the query changes,
// the next one on loadMore() ("Show more"). Pages are appended, never replaced,
// so the coach keeps the place in the list. A response for an old query is
// ignored. Unexpected errors (500, 503, network) are also shown as a toast.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';
import { useAppState } from '../state/appState';
import type { Page } from '../types/api';

export interface PagedList<T> {
  items: T[];
  /** matching items on all pages; null until the first page arrives */
  total: number | null;
  /** first page is loading (the list is replaced) */
  loading: boolean;
  /** a further page is loading (the list stays) */
  loadingMore: boolean;
  /** error of the first page; an error of a further page only shows a toast */
  error: ApiError | null;
  hasMore: boolean;
  loadMore: () => void;
  reload: () => void;
}

function toApiError(cause: unknown): ApiError {
  return cause instanceof ApiError ? cause : new ApiError(500, 'internal_error', String(cause));
}

export function usePagedList<T>(
  load: (offset: number) => Promise<Page<T>>,
  queryKey: string,
): PagedList<T> {
  const { notify } = useAppState();
  const [items, setItems] = useState<T[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [attempt, setAttempt] = useState(0);
  // the query that the shown items belong to; answers for other queries are dropped
  const current = useRef(queryKey);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    const key = `${queryKey}#${attempt}`;
    current.current = key;
    setLoading(true);
    setError(null);
    loadRef
      .current(0)
      .then((page) => {
        if (current.current !== key) return;
        setItems(page.items);
        setTotal(page.total);
      })
      .catch((cause: unknown) => {
        if (current.current !== key) return;
        const apiError = toApiError(cause);
        setError(apiError);
        setItems([]);
        setTotal(null);
        if (apiError.status !== 404 && apiError.status !== 422) notify(apiError.userMessage);
      })
      .finally(() => {
        if (current.current === key) setLoading(false);
      });
  }, [queryKey, attempt, notify]);

  const loadMore = useCallback(() => {
    const key = current.current;
    setLoadingMore(true);
    loadRef
      .current(items.length)
      .then((page) => {
        if (current.current !== key) return;
        setItems((shown) => [...shown, ...page.items]);
        setTotal(page.total);
      })
      .catch((cause: unknown) => {
        if (current.current === key) notify(toApiError(cause).userMessage);
      })
      .finally(() => {
        if (current.current === key) setLoadingMore(false);
      });
  }, [items.length, notify]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  const hasMore = total !== null && items.length < total;
  return { items, total, loading, loadingMore, error, hasMore, loadMore, reload };
}
