// Coach account: login, logout, the current coach and Settings
// (docs/api/reference/auth.md). The session cookie is set and deleted by the API.
import { apiGet, apiPatch, apiPost, apiPut } from './client';
import type { CoachAccount } from '../types/api';

export function fetchMe(): Promise<CoachAccount> {
  return apiGet<CoachAccount>('/auth/me');
}

export function login(email: string, password: string): Promise<CoachAccount> {
  return apiPost<CoachAccount>('/auth/login', { email, password });
}

export function logout(): Promise<void> {
  return apiPost<void>('/auth/logout');
}

export function updateDisplayName(displayName: string): Promise<CoachAccount> {
  return apiPatch<CoachAccount>('/auth/me', { display_name: displayName });
}

/** 204 with a new session cookie for this browser; other sessions are logged out. */
export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return apiPut<void>('/auth/me/password', {
    current_password: currentPassword,
    new_password: newPassword,
  });
}
