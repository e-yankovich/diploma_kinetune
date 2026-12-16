// Public check-in service (docs/api/reference/checkin.md): no authentication,
// the token of the link is the only key.
import type { CheckinAnswer, CheckinForm } from '../types/api';
import { apiGet, apiPost } from './client';

/** The same pattern as the API and the database: 43 characters of base64url. */
export const TOKEN_PATTERN = /^[A-Za-z0-9_-]{43}$/;

export function getCheckinForm(token: string): Promise<CheckinForm> {
  return apiGet<CheckinForm>(`/checkin/${token}`);
}

/** Sends one answer; the API answers 204 (nothing to read back). */
export function sendCheckin(token: string, answer: CheckinAnswer): Promise<void> {
  return apiPost<void>(`/checkin/${token}`, answer);
}
