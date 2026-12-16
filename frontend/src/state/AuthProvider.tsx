// Provider of the auth state (see auth.ts). It is the element of a layout
// route around the login page and every coach screen, so the participant's
// check-in (/c/:token) never asks for the coach.
// On start it asks GET /auth/me once; any later 401 from any request
// (expired session, password changed on another device) sets the state to
// 'out', and RequireAuth sends the coach to the login page.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Outlet } from 'react-router-dom';
import * as authApi from '../api/auth';
import { ApiError, onUnauthorized } from '../api/client';
import type { CoachAccount } from '../types/api';
import { AuthContext, type AuthStatus } from './auth';

export function AuthProvider({ children }: { children?: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('checking');
  const [account, setAccountState] = useState<CoachAccount | null>(null);
  const [attempt, setAttempt] = useState(0);

  const setOut = useCallback(() => {
    setAccountState(null);
    setStatus('out');
  }, []);

  useEffect(() => onUnauthorized(setOut), [setOut]);

  useEffect(() => {
    let active = true;
    authApi
      .fetchMe()
      .then((me) => {
        if (!active) return;
        setAccountState(me);
        setStatus('in');
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) setOut();
        else setStatus('error');
      });
    return () => {
      active = false;
    };
  }, [attempt, setOut]);

  const signIn = useCallback(async (email: string, password: string) => {
    const me = await authApi.login(email, password);
    setAccountState(me);
    setStatus('in');
  }, []);

  const signOut = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setOut();
    }
  }, [setOut]);

  const setAccount = useCallback((next: CoachAccount) => setAccountState(next), []);
  const recheck = useCallback(() => {
    setStatus('checking');
    setAttempt((n) => n + 1);
  }, []);

  const value = useMemo(
    () => ({ status, account, signIn, signOut, setAccount, recheck }),
    [status, account, signIn, signOut, setAccount, recheck],
  );
  return <AuthContext.Provider value={value}>{children ?? <Outlet />}</AuthContext.Provider>;
}
