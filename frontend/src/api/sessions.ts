// Sessions service: one function per API endpoint (docs/api/reference/sessions.md).
import type {
  CheckinCount,
  CheckinSummary,
  Page,
  PlanSummary,
  SessionDetail,
  SessionScope,
  SessionSummary,
} from '../types/api';
import { apiDelete, apiGet, apiPatch, apiPost } from './client';
import { PAGE_SIZE } from './exercises';

export function listSessions(
  scope: SessionScope,
  page: { limit: number; offset: number } = { limit: PAGE_SIZE, offset: 0 },
): Promise<Page<SessionSummary>> {
  return apiGet<Page<SessionSummary>>('/sessions', { scope, ...page });
}

/** Group names of earlier sessions, the most recently used first (at most 10). */
export function listGroupNames(q = ''): Promise<string[]> {
  return apiGet<string[]>('/sessions/groups', { q: q.trim() });
}

export function getSession(id: number): Promise<SessionDetail> {
  return apiGet<SessionDetail>(`/sessions/${id}`);
}

export interface SessionFields {
  plan_id: number;
  group_name: string;
  /** with a time zone offset, e.g. 2026-12-22T19:00:00+02:00 */
  starts_at: string;
}

export function createSession(fields: SessionFields): Promise<SessionDetail> {
  return apiPost<SessionDetail>('/sessions', fields);
}

export function updateSession(
  id: number,
  change: Partial<SessionFields> & { participants_present?: number },
): Promise<SessionDetail> {
  return apiPatch<SessionDetail>(`/sessions/${id}`, change);
}

/** 204 No Content */
export function deleteSession(id: number): Promise<void> {
  return apiDelete<void>(`/sessions/${id}`);
}

export function closeCheckin(id: number, participantsPresent: number): Promise<SessionDetail> {
  return apiPost<SessionDetail>(`/sessions/${id}/close`, {
    participants_present: participantsPresent,
  });
}

/** The live counter: only the number and the status. */
export function getCheckinCount(id: number): Promise<CheckinCount> {
  return apiGet<CheckinCount>(`/sessions/${id}/checkins/count`);
}

/** Plans a session can use (ready or locked) for the plan picker. */
/** Aggregated answers (counts only); shown after the check-in is closed. */
export function getCheckinSummary(id: number): Promise<CheckinSummary> {
  return apiGet<CheckinSummary>(`/sessions/${id}/checkins/summary`);
}

export function listSchedulablePlans(
  q: string,
  sort: 'recently_used' | 'title' | 'duration',
  page: { limit: number; offset: number },
): Promise<Page<PlanSummary>> {
  return apiGet<Page<PlanSummary>>('/plans', {
    q: q.trim().length >= 2 ? q.trim() : '',
    sort,
    schedulable: true,
    ...page,
  });
}

/** The participant link of a session (the form is served by this app at /c/<token>). */
export function checkinLink(token: string, origin: string = window.location.origin): string {
  return `${origin}/c/${token}`;
}
