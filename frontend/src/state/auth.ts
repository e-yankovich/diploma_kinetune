// Auth state: who is logged in. The token itself is an HttpOnly cookie that
// scripts cannot read, so the app learns the state from GET /auth/me and from
// 401 answers (see AuthProvider).
import { createContext, useContext } from 'react';
import type { CoachAccount } from '../types/api';

export type AuthStatus = 'checking' | 'in' | 'out' | 'error';

export interface AuthContextValue {
  status: AuthStatus;
  /** the logged-in coach; null unless status is 'in' */
  account: CoachAccount | null;
  /** logs in; throws ApiError (401 wrong e-mail or password, 429 locked) */
  signIn: (email: string, password: string) => Promise<void>;
  /** deletes the cookie; the state is 'out' afterwards even on a network error */
  signOut: () => Promise<void>;
  /** after Settings changed the account (new display name) */
  setAccount: (account: CoachAccount) => void;
  /** asks GET /auth/me again (after a network error) */
  recheck: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
