// A locked plan (Figma "4b · Locked plan"): read only, by phase. A plan is
// locked for ever once the check-in of a session that uses it is closed, so
// past classes keep exactly this plan; changes go into a copy ("Duplicate to
// edit"). It can still be used for new sessions ("Schedule a session").
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { copyPlan } from '../api/plans';
import { useAppState } from '../state/appState';
import { PHASES, type PlanDetail } from '../types/api';
import { plural } from '../utils/format';
import { formatClock, itemsOf, PHASE_LABEL, phaseSeconds } from '../utils/planBuilder';
import { itemFactsText, lockedFactsText, scheduleLink } from '../utils/planText';
import { Button } from './Button';
import { Chip } from './Chip';
import { PlanStatusChip } from './PlanTable';
import { buttonClass } from './buttonClass';

export function LockedPlanView({ plan }: { plan: PlanDetail }) {
  const navigate = useNavigate();
  const { notify } = useAppState();
  const [busy, setBusy] = useState(false);

  async function duplicate() {
    setBusy(true);
    try {
      const copy = await copyPlan(plan.id);
      notify(`Copy created: ${copy.title}`, 'info');
      navigate(`/plans/${copy.id}`);
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.userMessage : 'The plan could not be copied.');
      setBusy(false);
    }
  }

  return (
    <div className="locked-plan">
      <Link to="/plans" className="breadcrumb">
        ‹ Plans
      </Link>
      <div>
        <div className="builder__title-row locked-plan__title">
          <h1 className="builder__title">{plan.title}</h1>
          <PlanStatusChip plan={plan} />
        </div>
        <p className="muted locked-plan__facts">{lockedFactsText(plan, new Date())}</p>
      </div>
      <div className="locked-plan__banner">
        <svg
          viewBox="0 0 16 16"
          width="16"
          height="16"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
        >
          <rect x="3" y="7" width="10" height="7" rx="1.5" />
          <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
        </svg>
        <p>
          This plan was used in {plural(plan.used_count, 'class', 'classes')}, so it can’t be
          changed: past classes keep exactly this plan. You can still schedule it. Make a copy to
          edit it.
        </p>
      </div>
      <div className="locked-plan__actions">
        <Link to={scheduleLink(plan.id)} className={buttonClass({ size: 'large' })}>
          Schedule a session
        </Link>
        <Button variant="secondary" size="large" disabled={busy} onClick={() => void duplicate()}>
          Duplicate to edit
        </Button>
      </div>
      {PHASES.map((phase) => {
        const items = itemsOf(plan, phase);
        return (
          <section key={phase} className="locked-plan__phase" aria-labelledby={`locked-${phase}`}>
            <div className="locked-plan__phase-head">
              <h2 id={`locked-${phase}`}>{PHASE_LABEL[phase]}</h2>
              <span className="muted">{formatClock(phaseSeconds(plan, phase))}</span>
            </div>
            {items.length === 0 ? (
              <p className="muted">No exercises.</p>
            ) : (
              <ol className="locked-plan__items">
                {items.map((item) => (
                  <li key={item.id} className="locked-item">
                    <span className="locked-item__number">{item.position}</span>
                    <span className="locked-item__text">
                      <span className="locked-item__name">{item.exercise.name}</span>
                      <span className="muted">{itemFactsText(item)}</span>
                      {!item.exercise.is_active && (
                        <Chip tone="hard">Not in the library any more</Chip>
                      )}
                    </span>
                    <span className="locked-item__time">{formatClock(item.duration_sec)}</span>
                  </li>
                ))}
              </ol>
            )}
          </section>
        );
      })}
    </div>
  );
}
