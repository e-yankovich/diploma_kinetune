// The recommendation agent of a session: is AI available, does the session have an
// AI set, how far is the latest run. While a run works the state is asked every 2 s
// in a visible tab. A failed request is not shown: the Rules set works without AI
// (NFR9), and the next request tries again.
import { useCallback, useEffect, useState } from 'react';
import { askAgent, getAgentState } from '../api/sessions';
import type { AgentState } from '../types/api';

export const AGENT_POLL_MS = 2_000;

export interface Agent {
  state: AgentState | null;
  /** starts a run; throws the API error (e.g. decisions_exist) */
  ask: (wish: string, confirmReplace?: boolean) => Promise<void>;
}

/** `version`: loads the state again when it changes (a new number present deletes the sets). */
export function useAgent(sessionId: number, enabled: boolean, version: number | null): Agent {
  const [state, setState] = useState<AgentState | null>(null);
  const running = state?.run?.status === 'running';

  useEffect(() => {
    setState(null);
    if (!enabled) return undefined;
    let cancelled = false;
    getAgentState(sessionId)
      .then((next) => {
        if (!cancelled) setState(next);
      })
      .catch(() => {
        // no AI card; the Rules set is complete
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId, enabled, version]);

  useEffect(() => {
    if (!running) return undefined;
    let cancelled = false;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      getAgentState(sessionId)
        .then((next) => {
          if (!cancelled) setState(next);
        })
        .catch(() => {
          // keep the last state; the next tick tries again
        });
    }, AGENT_POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [sessionId, running]);

  const ask = useCallback(
    async (wish: string, confirmReplace = false) => {
      setState(await askAgent(sessionId, wish, confirmReplace));
    },
    [sessionId],
  );
  return { state, ask };
}
