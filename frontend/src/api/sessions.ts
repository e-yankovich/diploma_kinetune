// Sessions service: one function per API endpoint (docs/api/reference/sessions.md).
import type {
  AgentState,
  CheckinCount,
  CheckinSummary,
  Decision,
  Page,
  PlanSummary,
  PreparationFinishResult,
  RecommendationSet,
  SessionClassPlan,
  SessionDetail,
  SessionRecommendations,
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
  change: Partial<SessionFields> & {
    participants_present?: number;
    /** the coach confirmed that a new number deletes the decisions (409 decisions_exist without it) */
    confirm_recalculation?: boolean;
  },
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

/** One set of recommendations in class order (empty while the check-in is open). */
export function getRecommendations(
  id: number,
  set: RecommendationSet = 'rules',
): Promise<SessionRecommendations> {
  return apiGet<SessionRecommendations>(
    `/sessions/${id}/recommendations`,
    set === 'ai' ? { set } : {},
  );
}

/** Is AI available, does the session have an AI set, how far is the latest run. */
export function getAgentState(id: number): Promise<AgentState> {
  return apiGet<AgentState>(`/sessions/${id}/agent`);
}

/** "Ask AI": starts a run in the background and answers at once. */
export function askAgent(id: number, wish: string, confirmReplace = false): Promise<AgentState> {
  return apiPost<AgentState>(`/sessions/${id}/agent`, {
    wish: wish.trim() || null,
    confirm_replace: confirmReplace,
  });
}

/** Accept or decline one card; the answer is the whole list of its set. */
export function decide(
  sessionId: number,
  recommendationId: number,
  decision: Decision,
): Promise<SessionRecommendations> {
  return apiPost<SessionRecommendations>(
    `/sessions/${sessionId}/recommendations/${recommendationId}/decision`,
    { decision },
  );
}

/** Undo: the card is undecided again; the answer is the whole list. */
export function undoDecision(
  sessionId: number,
  recommendationId: number,
): Promise<SessionRecommendations> {
  return apiDelete<SessionRecommendations>(
    `/sessions/${sessionId}/recommendations/${recommendationId}/decision`,
  );
}

/** closed -> reviewed with one set of recommendations; new warnings of the session plan wait for confirmWarnings. */
export function finishPreparation(
  id: number,
  set: RecommendationSet,
  confirmWarnings = false,
): Promise<PreparationFinishResult> {
  return apiPost<PreparationFinishResult>(`/sessions/${id}/finish-preparation`, {
    recommendation_set: set,
    confirm_warnings: confirmWarnings,
  });
}

/** The plan of the class with the coach's decisions (class view; any session status). */
export function getClassPlan(id: number): Promise<SessionClassPlan> {
  return apiGet<SessionClassPlan>(`/sessions/${id}/plan`);
}

/**
 * "Finish class": reviewed -> done, cannot be undone. A class without check-ins that is
 * still open sends the number present and is completed at once.
 */
export function finishClass(id: number, participantsPresent?: number): Promise<SessionDetail> {
  return apiPost<SessionDetail>(
    `/sessions/${id}/finish`,
    participantsPresent === undefined ? {} : { participants_present: participantsPresent },
  );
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
