// Plans list as a table (Figma "3 · Plans list"). On small screens each row is
// laid out as a card (name + status, then one line of facts): one markup, no
// horizontal scroll. The name link covers the row and opens the plan; the row
// actions (Continue for a draft, Schedule for a ready or locked plan, the "…" menu) lie
// above it and are shown on desktop only.
import { Link } from 'react-router-dom';
import type { PlanSummary } from '../types/api';
import { formatDay, formatMinutes } from '../utils/format';
import { factsText, scheduleLink, usageText } from '../utils/planText';
import { Chip } from './Chip';
import { RowMenu } from './RowMenu';
import { buttonClass } from './buttonClass';

interface Props {
  plans: PlanSummary[];
  /** plan being copied: its menu action is disabled meanwhile */
  copyingId: number | null;
  onDuplicate: (plan: PlanSummary) => void;
  now?: Date;
}

export function PlanStatusChip({ plan }: { plan: PlanSummary }) {
  switch (plan.display_status) {
    case 'locked':
      return (
        <Chip tone="locked">
          <svg
            className="chip__icon"
            viewBox="0 0 12 12"
            width="11"
            height="11"
            aria-hidden="true"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.4"
          >
            <rect x="2.2" y="5.2" width="7.6" height="5.6" rx="1.2" />
            <path d="M4 5.2V3.8a2 2 0 0 1 4 0v1.4" />
          </svg>
          Locked
        </Chip>
      );
    case 'ready':
      return <Chip tone="ready">Ready</Chip>;
    default:
      return <Chip>Draft</Chip>;
  }
}

export function PlanTable({ plans, copyingId, onDuplicate, now = new Date() }: Props) {
  return (
    <div className="table-wrap">
      <table className="table plan-table">
        <caption className="visually-hidden">Plans</caption>
        <thead>
          <tr>
            <th scope="col">Name</th>
            <th scope="col">Duration</th>
            <th scope="col">Exercises</th>
            <th scope="col">Status</th>
            <th scope="col">Last used</th>
            <th scope="col">
              <span className="visually-hidden">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {plans.map((plan) => (
            <tr key={plan.id}>
              <td className="plan-table__name">
                <Link to={`/plans/${plan.id}`} className="table__link">
                  {plan.title}
                </Link>
                <span className="plan-table__usage">{usageText(plan, now)}</span>
                <span className="plan-table__facts">{factsText(plan, now)}</span>
              </td>
              <td className="plan-table__wide">{formatMinutes(plan.duration_sec)}</td>
              <td className="plan-table__wide">{plan.item_count}</td>
              <td className="plan-table__status">
                <PlanStatusChip plan={plan} />
              </td>
              <td className="plan-table__wide">
                {plan.last_used_at ? formatDay(plan.last_used_at, now) : '—'}
              </td>
              <td className="plan-table__wide plan-table__actions">
                {plan.display_status === 'draft' ? (
                  <Link
                    to={`/plans/${plan.id}`}
                    className={buttonClass({ variant: 'secondary' })}
                    aria-label={`Continue ${plan.title}`}
                  >
                    Continue
                  </Link>
                ) : (
                  <Link
                    to={scheduleLink(plan.id)}
                    className={buttonClass({ variant: 'secondary' })}
                    aria-label={`Schedule ${plan.title}`}
                  >
                    Schedule
                  </Link>
                )}
                <RowMenu
                  label={`More actions for ${plan.title}`}
                  actions={[
                    {
                      label: 'Duplicate',
                      disabled: copyingId === plan.id,
                      onSelect: () => onDuplicate(plan),
                    },
                  ]}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
