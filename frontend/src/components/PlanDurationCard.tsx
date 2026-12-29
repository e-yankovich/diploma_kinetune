// Duration summary of the builder: calculated minutes against the target
// (BR8, ±5 minutes), a bar with the allowed window and the target mark, the time of each phase and
// the target choice. On phones it also holds the warnings pill that opens
// the plan check (on wide screens the check is a side panel).
import { forwardRef } from 'react';
import { PHASES, type PlanDetail, type PlanWarning } from '../types/api';
import { plural } from '../utils/format';
import {
  durationScale,
  formatClock,
  PHASE_LABEL,
  phaseSeconds,
  TARGET_CHOICES,
  targetState,
} from '../utils/planBuilder';
import checkIcon from '../assets/icons/check-small-green.svg';
import { PillSelect } from './PillSelect';

interface Props {
  plan: PlanDetail | null;
  warnings: PlanWarning[] | null;
  targetError: string | null;
  onTarget: (minutes: number | null) => void;
  onShowWarnings: () => void;
}

export const PlanDurationCard = forwardRef<HTMLDivElement, Props>(function PlanDurationCard(
  { plan, warnings, targetError, onTarget, onShowWarnings },
  ref,
) {
  const seconds = plan?.duration_sec ?? 0;
  const target = plan?.target_duration_min ?? null;
  const state = targetState(seconds, target);
  const choices =
    target !== null && !TARGET_CHOICES.includes(target)
      ? [...TARGET_CHOICES, target].sort((a, b) => a - b)
      : TARGET_CHOICES;
  const scale = durationScale(seconds, target);

  return (
    <section className="card duration-card" aria-label="Duration">
      <div className="duration-card__top">
        <p className="duration-card__minutes">
          <strong>{Math.round(seconds / 60)} min</strong>
          {target !== null && <span className="muted"> of {target} min target</span>}
        </p>
        {state.kind === 'within' && (
          <span className="chip chip--ready duration-card__state">
            <img src={checkIcon} alt="" width={14} height={14} />
            Within ±5 min
          </span>
        )}
        {(state.kind === 'over' || state.kind === 'under') && (
          <span className="chip chip--keep-in-mind duration-card__state">
            {state.minutes} min {state.kind === 'over' ? 'over' : 'under'} the target
          </span>
        )}
        <div ref={ref} className="duration-card__target">
          <PillSelect
            kind="choice"
            compact
            label="Target"
            value={target === null ? '' : String(target)}
            options={[
              { value: '', label: 'not set' },
              ...choices.map((m) => ({ value: String(m), label: `${m} min` })),
            ]}
            onChange={(v) => onTarget(v === '' ? null : Number(v))}
          />
        </div>
      </div>
      {targetError && (
        <p className="field__error" role="alert">
          {targetError}
        </p>
      )}
      {target !== null && (
        <div className="duration-bar" aria-hidden="true">
          <span
            className="duration-bar__window"
            style={{
              left: `${scale.windowStart}%`,
              width: `${scale.windowEnd - scale.windowStart}%`,
            }}
          />
          <span className="duration-bar__fill" style={{ width: `${scale.total}%` }} />
          <span className="duration-bar__target" style={{ left: `${scale.target}%` }} />
        </div>
      )}
      <p className="duration-card__phases muted">
        {PHASES.map((phase) => (
          <span key={phase}>
            {PHASE_LABEL[phase]} {formatClock(phaseSeconds(plan, phase))}
          </span>
        ))}
      </p>
      {warnings !== null && warnings.length > 0 && (
        <button type="button" className="warnings-pill" onClick={onShowWarnings}>
          <span>⚠ {plural(warnings.length, 'warning')}</span>
          <span>Show ›</span>
        </button>
      )}
    </section>
  );
});
