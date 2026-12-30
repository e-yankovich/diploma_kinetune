// /sessions/:id — one session (Figma "7 · Session"). While the check-in is open:
// the live number of check-ins (polled every 5 s), the check-in link with its
// QR code, "Copy link", "Show QR", "Close check-in" with the number of people
// present, and editing or deleting the session. After closing: the check-in
// summary (group counts only, US3.4) with the number of people present, which
// can change while the session is closed. It is not shown while the check-in is
// open: a live summary would let the coach link a new answer to the person who
// has just scanned the code. After closing the page is "Prepare for class"
// (Figma "9"): the class plan with the recommendation cards; the coach accepts
// or declines each one (Undo until "Finish preparation"), then finishes the
// preparation. A new number present recalculates the recommendations; when the
// coach has decided any, a confirmation comes first. "Finish preparation" opens
// the class view (/sessions/:id/class), which is linked here in every status.
// AI is a second mode (US4.4, US4.5): the coach can ask for another whole set of
// suggestions; the switch "Rules | AI" says which set is shown, decided and used.
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { getPlan } from '../api/plans';
import {
  checkinLink,
  closeCheckin,
  decide,
  deleteSession,
  finishPreparation,
  getCheckinSummary,
  getRecommendations,
  getSession,
  undoDecision,
  updateSession,
  type SessionFields,
} from '../api/sessions';
import { AiCard } from '../components/AiCard';
import { Button } from '../components/Button';
import { CheckinSummaryCard } from '../components/CheckinSummaryCard';
import { Dialog } from '../components/Dialog';
import { PreparationPlan } from '../components/PreparationPlan';
import { PresentDialog } from '../components/PresentDialog';
import { QrCode } from '../components/QrCode';
import { SessionFormDialog } from '../components/SessionFormDialog';
import { SessionStatusChip } from '../components/SessionList';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { AiNotes, SuggestionSource, WishAnswer } from '../components/SuggestionSource';
import { buttonClass } from '../components/buttonClass';
import { useAgent } from '../hooks/useAgent';
import { useAsync } from '../hooks/useAsync';
import { useCheckinCount } from '../hooks/useSessions';
import { useAppState } from '../state/appState';
import type {
  Decision,
  PlanWarning,
  RecommendationCard,
  RecommendationSet,
  SessionDetail,
  SessionRecommendations,
} from '../types/api';
import { plural } from '../utils/format';
import { groupPath } from '../utils/groupText';
import { failedTitle } from '../utils/agentText';
import { undecidedHint } from '../utils/recommendationText';
import { notCompletedHint, planLine, startText } from '../utils/sessionText';

type Sheet =
  | 'close'
  | 'present'
  | 'recalculate'
  | 'askAgain'
  | 'warnings'
  | 'edit'
  | 'delete'
  | null;

const decidedIn = (recs: SessionRecommendations | null) =>
  recs?.items.filter((c) => c.decision !== null).length ?? 0;

function errorText(cause: unknown, fallback: string): string {
  return cause instanceof ApiError ? cause.userMessage : fallback;
}

export function SessionPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const { notify } = useAppState();
  const loaded = useAsync(() => getSession(sessionId), [sessionId]);
  const [session, setSession] = useState<SessionDetail | null>(null);
  const [sheet, setSheet] = useState<Sheet>(null);
  const [busy, setBusy] = useState(false);
  const [sheetError, setSheetError] = useState<string | null>(null);
  const [rulesRecs, setRulesRecs] = useState<SessionRecommendations | null>(null);
  const [aiRecs, setAiRecs] = useState<SessionRecommendations | null>(null);
  /** the set the coach has chosen; null: not yet (see `shown`) */
  const [chosen, setChosen] = useState<RecommendationSet | null>(null);
  const [askingAgain, setAskingAgain] = useState(false);
  const [wish, setWish] = useState('');
  const [askError, setAskError] = useState<string | null>(null);
  const [busyCard, setBusyCard] = useState<number | null>(null);
  const [newPresent, setNewPresent] = useState<number | null>(null);
  const [newWarnings, setNewWarnings] = useState<PlanWarning[]>([]);

  useEffect(() => {
    if (loaded.data) setSession(loaded.data);
  }, [loaded.data]);

  // "Close check-in" on the sessions home opens this page with ?close=1
  useEffect(() => {
    if (session?.status === 'open' && search.get('close') === '1') {
      setSheet('close');
      setSearch({}, { replace: true });
    }
  }, [session, search, setSearch]);

  const live = useCheckinCount(
    sessionId,
    session?.checkin_count ?? 0,
    session?.status ?? 'closed',
    Boolean(session),
  );

  // group counts after closing; loaded again when the number present changes
  const summaryReady = Boolean(session && session.status !== 'open');
  const summary = useAsync(
    () => (summaryReady ? getCheckinSummary(sessionId) : Promise.resolve(null)),
    [sessionId, summaryReady, session?.participants_present],
  );

  // the class plan and the recommendations after closing (again after a new number present)
  const plan = useAsync(
    () => (summaryReady && session ? getPlan(session.plan.id) : Promise.resolve(null)),
    [summaryReady, session?.plan.id],
  );
  const loadedRecs = useAsync(
    () => (summaryReady ? getRecommendations(sessionId) : Promise.resolve(null)),
    [sessionId, summaryReady, session?.participants_present],
  );
  useEffect(() => {
    if (loadedRecs.data) setRulesRecs(loadedRecs.data);
  }, [loadedRecs.data]);

  // the AI set: while preparing if there is one, later if the class uses it
  const agent = useAgent(
    sessionId,
    session?.status === 'closed',
    session?.participants_present ?? null,
  );
  const aiRunning = agent.state?.run?.status === 'running';
  const aiWanted =
    session?.status === 'closed'
      ? (agent.state?.has_set ?? false)
      : session?.recommendation_set === 'ai';
  const loadedAi = useAsync(
    () => (aiWanted ? getRecommendations(sessionId, 'ai') : Promise.resolve(null)),
    [sessionId, aiWanted, aiRunning, session?.participants_present],
  );
  useEffect(() => {
    setAiRecs(aiWanted ? loadedAi.data : null);
  }, [aiWanted, loadedAi.data]);

  // a run has ended while the page was open
  const wasRunning = useRef(false);
  useEffect(() => {
    if (wasRunning.current && agent.state?.run?.status === 'done') {
      notify('The AI set is ready', 'info');
    }
    wasRunning.current = aiRunning;
  }, [aiRunning, agent.state, notify]);

  // closed in another tab or on another device: show the new state
  useEffect(() => {
    if (session?.status === 'open' && live.status !== 'open') loaded.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live.status]);

  if (!Number.isInteger(sessionId) || sessionId < 1 || loaded.error?.status === 404) {
    return (
      <StateMessage
        title="Session not found"
        message="It may have been deleted. Go back to the sessions list."
      />
    );
  }
  if (loaded.error && !session) {
    return (
      <StateMessage
        kind="error"
        title="The session could not be loaded"
        message={loaded.error.userMessage}
        onRetry={loaded.reload}
      />
    );
  }
  if (!session) return <SkeletonRows />;

  const open = session.status === 'open';
  const preparing = session.status === 'closed';
  // while preparing: the coach's choice. Before it the AI set opens by itself, but never
  // takes the place of a Rules set the coach is already deciding on
  const suggested: RecommendationSet =
    aiRecs && (decidedIn(aiRecs) > 0 || decidedIn(rulesRecs) === 0) ? 'ai' : 'rules';
  let shown: RecommendationSet = session.recommendation_set;
  if (preparing) shown = aiRecs ? (chosen ?? suggested) : 'rules';
  const recs = shown === 'ai' ? aiRecs : rulesRecs;
  const cards = recs?.items ?? [];
  const decidedCount = decidedIn(rulesRecs) + decidedIn(aiRecs); // a new number resets both sets
  const aiState = preparing && (rulesRecs?.items.length ?? 0) > 0 ? agent.state : null;
  const lastFailed = Boolean(aiState?.run && failedTitle(aiState.run.status));
  const showAiCard =
    aiState !== null &&
    (aiRunning || (aiState.is_available && (!aiState.has_set || askingAgain || lastFailed)));
  let finishLabel = 'Finish preparation';
  if (session.checkin_count === 0) finishLabel = 'Start class';
  else if (aiRecs) finishLabel = shown === 'ai' ? 'Finish with AI set' : 'Finish with Rules set';
  const hint = preparing ? undecidedHint(cards) : null;
  const count = open ? live.count : session.checkin_count;
  const link = checkinLink(session.checkin_token);

  function openSheet(next: Sheet) {
    setSheetError(null);
    setBusy(false);
    setSheet(next);
  }

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setSheetError(null);
    try {
      await action();
      setSheet(null);
    } catch (cause) {
      setSheetError(errorText(cause, fallback));
    } finally {
      setBusy(false);
    }
  }

  function reloadSets() {
    loadedRecs.reload();
    loadedAi.reload();
  }

  async function askAi(text: string, confirmed: boolean) {
    setWish(text);
    if (!confirmed && decidedIn(aiRecs) > 0) {
      openSheet('askAgain');
      return;
    }
    setBusy(true);
    setAskError(null);
    try {
      await agent.ask(text, confirmed);
      setAskingAgain(false);
      setSheet(null);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'decisions_exist') {
        setSheet('askAgain'); // decided meanwhile (another tab): ask first
      } else {
        setAskError(errorText(cause, 'AI could not be asked.'));
        setSheet(null);
      }
    } finally {
      setBusy(false);
    }
  }

  async function onDecision(card: RecommendationCard, decision: Decision | null) {
    setBusyCard(card.id);
    setChosen(shown); // the coach works on this set: it stays open
    try {
      const saved =
        decision === null
          ? await undoDecision(sessionId, card.id)
          : await decide(sessionId, card.id, decision);
      if (saved.set === 'ai') setAiRecs(saved);
      else setRulesRecs(saved);
    } catch (cause) {
      notify(errorText(cause, 'The decision could not be saved.'));
      reloadSets(); // e.g. decided in another tab: show the current state
    } finally {
      setBusyCard(null);
    }
  }

  async function savePresent(present: number, confirmed: boolean) {
    setBusy(true);
    setSheetError(null);
    try {
      setSession(
        await updateSession(sessionId, {
          participants_present: present,
          ...(confirmed ? { confirm_recalculation: true } : {}),
        }),
      );
      setChosen(null);
      setAskingAgain(false);
      notify(confirmed ? 'Recommendations recalculated' : 'Number of people saved', 'info');
      setSheet(null);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'decisions_exist') {
        // decided meanwhile (another tab): ask first
        setNewPresent(present);
        setSheet('recalculate');
      } else {
        setSheetError(errorText(cause, 'The number could not be saved.'));
      }
    } finally {
      setBusy(false);
    }
  }

  async function finish(confirmWarnings: boolean) {
    setBusy(true);
    setSheetError(null);
    try {
      const result = await finishPreparation(sessionId, shown, confirmWarnings);
      setSession(result.session);
      if (result.session.status === 'closed') {
        setNewWarnings(result.warnings);
        setSheet('warnings');
      } else {
        setSheet(null);
        notify('Preparation finished', 'info');
        navigate(`/sessions/${sessionId}/class`);
      }
    } catch (cause) {
      const text = errorText(cause, 'The preparation could not be finished.');
      if (sheet === 'warnings') setSheetError(text);
      else notify(text);
      reloadSets();
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      notify('Link copied', 'info');
    } catch {
      notify('The link could not be copied. Select it and copy it by hand.');
    }
  }

  async function save(change: Partial<SessionFields>) {
    if (Object.keys(change).length === 0) {
      setSheet(null);
      return;
    }
    const saved = await updateSession(sessionId, change);
    setSession(saved);
    setSheet(null);
    notify('Session saved', 'info');
  }

  return (
    <div className="session-page">
      <Link to="/sessions" className="breadcrumb">
        ‹ Sessions
      </Link>
      <header className="session-page__head">
        {preparing ? (
          <>
            <p className="muted">
              {session.group_name} · {startText(session.starts_at)}
            </p>
            <h1 className="session-page__title">Prepare for class</h1>
          </>
        ) : (
          <>
            <p className="muted">{startText(session.starts_at)}</p>
            <h1 className="session-page__title">{session.group_name}</h1>
          </>
        )}
        <p className="session-page__facts">
          <span className="muted">{planLine(session)}</span>
          <SessionStatusChip session={session} />
          <Link to={groupPath(session.group_name)} className="text-link">
            Group history
          </Link>
        </p>
      </header>

      {session.display_status === 'not_completed' && (
        <p className="notice">{notCompletedHint(session)}</p>
      )}

      <div
        className={
          open ? 'session-page__columns' : 'session-page__columns session-page__columns--prepare'
        }
      >
        {open && (
          <section className="card count-card" aria-label="Check-ins">
            <span className="count-card__number" aria-live="polite">
              {count}
            </span>
            <span>
              <strong>checked in</strong>
              <span className="count-card__note">Updates live</span>
            </span>
          </section>
        )}
        {open && (
          <section className="card share-card" aria-labelledby="share-title">
            <h2 id="share-title" className="card__title">
              Share before class
            </h2>
            <p className="muted">
              Send the link to the group chat or show the QR code in the studio.
            </p>
            <QrCode value={link} label="QR code of the check-in link" className="share-card__qr" />
            <p className="link-box">{link}</p>
            <div className="share-card__actions">
              <Button variant="secondary" onClick={() => void copy()}>
                Copy link
              </Button>
              <Link
                to={`/sessions/${session.id}/qr`}
                className={buttonClass({ variant: 'secondary' })}
              >
                Show QR
              </Link>
            </div>
          </section>
        )}
        <div className="session-page__main">
          {!open && summary.data && (
            <CheckinSummaryCard
              summary={summary.data}
              onChangePresent={session.status === 'closed' ? () => openSheet('present') : undefined}
            />
          )}
          {!open && summary.error && (
            <StateMessage
              kind="error"
              title="The check-in summary could not be loaded"
              message={summary.error.userMessage}
              onRetry={summary.reload}
            />
          )}
          {showAiCard && aiState && (
            <AiCard
              key={`${aiState.run?.id ?? 0}-${askingAgain}`}
              run={aiState.run}
              hasSet={aiState.has_set}
              busy={busy}
              error={askError}
              onAsk={(text) => void askAi(text, false)}
              onCancel={
                askingAgain && !aiRunning
                  ? () => {
                      setAskingAgain(false);
                      setAskError(null);
                    }
                  : undefined
              }
            />
          )}
        </div>
        <div className="session-page__plan">
          {preparing && aiRecs && (
            <SuggestionSource
              shown={shown}
              ai={aiRecs}
              onChange={setChosen}
              onAskAgain={
                aiState?.is_available && !showAiCard ? () => setAskingAgain(true) : undefined
              }
            />
          )}
          {recs?.most_of_main_part_affected && (
            <p className="notice">
              Many exercises of the main part are affected. Consider another plan for this class.
            </p>
          )}
          {!open && loadedRecs.error && (
            <StateMessage
              kind="error"
              title="The recommendations could not be loaded"
              message={loadedRecs.error.userMessage}
              onRetry={loadedRecs.reload}
            />
          )}
          {!open && plan.data && recs && (
            <PreparationPlan
              plan={plan.data}
              cards={cards}
              base={recs.base_count}
              editable={preparing}
              busyId={busyCard}
              onDecide={(card, decision) => void onDecision(card, decision)}
              onUndo={(card) => void onDecision(card, null)}
            />
          )}
          {!open && (plan.loading || loadedRecs.loading || loadedAi.loading) && !recs && (
            <SkeletonRows />
          )}
        </div>
        <div className="session-page__foot">
          {!preparing && shown === 'ai' && aiRecs?.agent?.wish && (
            <div className="card source-card">
              <WishAnswer ai={aiRecs} />
            </div>
          )}
          {shown === 'ai' && aiRecs?.agent && <AiNotes notes={aiRecs.agent.notes} />}

          {preparing && recs && (
            <div className="session-page__close">
              {hint && (
                <p id="finish-hint" className="hint prep-footer__hint">
                  {hint}
                </p>
              )}
              <Button
                size="large"
                block
                disabled={busy || hint !== null}
                aria-describedby={hint ? 'finish-hint' : undefined}
                onClick={() => void finish(false)}
              >
                {finishLabel}
              </Button>
            </div>
          )}

          {!preparing && (
            <Link
              to={`/sessions/${session.id}/class`}
              className={buttonClass({
                variant: session.status === 'reviewed' ? 'primary' : 'secondary',
                size: 'large',
                block: true,
              })}
            >
              {session.status === 'done' ? 'Class plan as taught' : 'Open class view'}
            </Link>
          )}

          <Link to={`/plans/${session.plan.id}`} className="card plan-link">
            <span>
              <span className="plan-link__label">Class plan</span>
              <span className="plan-link__title">
                {session.plan.title} · {plural(session.plan.item_count, 'exercise')}
              </span>
            </span>
            <span aria-hidden="true">›</span>
          </Link>

          {open && (
            <div className="session-page__close">
              <Button size="large" block onClick={() => openSheet('close')}>
                Close check-in
              </Button>
              <p className="hint">
                Close it when the class is about to start. You will enter how many people came, and
                recommendations will appear.
              </p>
            </div>
          )}

          {open && (
            <div className="session-page__manage">
              <Button variant="secondary" onClick={() => openSheet('edit')}>
                Edit session
              </Button>
              <Button
                variant="secondary"
                disabled={count > 0}
                aria-describedby={count > 0 ? 'delete-note' : undefined}
                onClick={() => openSheet('delete')}
              >
                Delete session
              </Button>
              {count > 0 && (
                <p id="delete-note" className="hint">
                  People have checked in, so the session can’t be deleted.
                </p>
              )}
            </div>
          )}
        </div>
      </div>

      {sheet === 'close' && (
        <PresentDialog
          checkinCount={count}
          busy={busy}
          error={sheetError}
          onClose={() => setSheet(null)}
          onSubmit={(present) =>
            void run(async () => {
              setSession(await closeCheckin(sessionId, present));
              notify('Check-in closed', 'info');
            }, 'The check-in could not be closed.')
          }
        />
      )}
      {sheet === 'present' && (
        <PresentDialog
          checkinCount={session.checkin_count}
          current={session.participants_present}
          busy={busy}
          error={sheetError}
          onClose={() => setSheet(null)}
          onSubmit={(present) => {
            if (present !== session.participants_present && decidedCount > 0) {
              setNewPresent(present);
              setSheet('recalculate');
              return;
            }
            void savePresent(present, false);
          }}
        />
      )}
      {sheet === 'recalculate' && newPresent !== null && (
        <Dialog title="Recalculate the recommendations?" onClose={() => setSheet(null)}>
          <p>
            Changing the number will recalculate the recommendations. Your{' '}
            {plural(decidedCount, 'decision')} will be reset.
          </p>
          {sheetError && (
            <p className="field__error" role="alert">
              {sheetError}
            </p>
          )}
          <div className="dialog__actions">
            <Button
              variant="dark"
              size="large"
              block
              disabled={busy}
              onClick={() => void savePresent(newPresent, true)}
            >
              Change to {newPresent}
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setSheet(null)}>
              Keep {session.participants_present}
            </Button>
          </div>
        </Dialog>
      )}
      {sheet === 'askAgain' && (
        <Dialog title="Ask AI for a new set?" onClose={() => setSheet(null)}>
          <p>
            The new set replaces the present AI set. Your {plural(decidedIn(aiRecs), 'decision')} on
            it will be reset. The Rules set stays as it is.
          </p>
          <div className="dialog__actions">
            <Button
              variant="dark"
              size="large"
              block
              disabled={busy}
              onClick={() => void askAi(wish, true)}
            >
              Ask AI again
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setSheet(null)}>
              Keep this set
            </Button>
          </div>
        </Dialog>
      )}
      {sheet === 'warnings' && (
        <Dialog
          title={`Finish with ${plural(newWarnings.length, 'new warning')}?`}
          onClose={() => setSheet(null)}
        >
          <p>With your decisions the class plan breaks these rules:</p>
          <ul className="prep-warnings">
            {newWarnings.map((w) => (
              <li key={`${w.rule_id}-${w.item_ids.join('-')}`}>{w.message}</li>
            ))}
          </ul>
          {sheetError && (
            <p className="field__error" role="alert">
              {sheetError}
            </p>
          )}
          <div className="dialog__actions">
            <Button
              variant="dark"
              size="large"
              block
              disabled={busy}
              onClick={() => void finish(true)}
            >
              Finish anyway
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setSheet(null)}>
              Back to preparation
            </Button>
          </div>
        </Dialog>
      )}
      {sheet === 'edit' && (
        <SessionFormDialog
          session={{ ...session, checkin_count: count }}
          onSubmit={save}
          onClose={() => setSheet(null)}
        />
      )}
      {sheet === 'delete' && (
        <Dialog title="Delete this session?" onClose={() => setSheet(null)}>
          <p>The check-in link stops working. This cannot be undone.</p>
          {sheetError && (
            <p className="field__error" role="alert">
              {sheetError}
            </p>
          )}
          <div className="dialog__actions">
            <Button
              variant="dark"
              size="large"
              block
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await deleteSession(sessionId);
                  notify('Session deleted', 'info');
                  navigate('/sessions');
                }, 'The session could not be deleted.')
              }
            >
              Delete session
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setSheet(null)}>
              Cancel
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
