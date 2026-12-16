// Aggregated check-in answers after the check-in is closed (US3.4; Figma
// "Check-in summary"): people present (with a pencil to change the number while
// the session is closed) and check-ins, then one row per factor that anyone
// reported: "Knee · 3 of 8" with a bar. Only group counts, never a single answer.
// Shares are counted from base_count: the people present, or the check-ins when
// there are more check-ins than people (then a warning says so).
import inboxIcon from '../assets/icons/inbox.svg';
import pencilIcon from '../assets/icons/pencil.svg';
import type { CheckinSummary } from '../types/api';
import { summaryFactors } from '../utils/sessionText';

interface Props {
  summary: CheckinSummary;
  /** the number present can still change (session closed) */
  onChangePresent?: () => void;
}

export function CheckinSummaryCard({ summary, onChangePresent }: Props) {
  if (summary.checkin_count === 0) {
    return (
      <section
        className="card checkin-summary checkin-summary--empty"
        aria-labelledby="summary-title"
      >
        <span className="checkin-summary__disc">
          <img src={inboxIcon} alt="" width={32} height={32} />
        </span>
        <h2 id="summary-title" className="checkin-summary__empty-title">
          No check-ins received
        </h2>
        <p className="muted">Nobody checked in for this class. Stick to your plan.</p>
        {summary.participants_present !== null && (
          <p className="checkin-summary__present-line">
            {summary.participants_present} present
            {onChangePresent && (
              <button
                type="button"
                className="checkin-summary__edit"
                aria-label="Change the number of people present"
                onClick={onChangePresent}
              >
                <img src={pencilIcon} alt="" width={16} height={16} />
              </button>
            )}
          </p>
        )}
      </section>
    );
  }

  const factors = summaryFactors(summary);
  const base = summary.base_count;
  return (
    <section className="card checkin-summary" aria-labelledby="summary-title">
      <h2 id="summary-title" className="visually-hidden">
        Check-in summary
      </h2>
      <div className="checkin-summary__stats">
        {summary.participants_present !== null && (
          <div className="checkin-summary__stat">
            <span className="checkin-summary__value">
              {summary.participants_present}
              {onChangePresent && (
                <button
                  type="button"
                  className="checkin-summary__edit"
                  aria-label="Change the number of people present"
                  onClick={onChangePresent}
                >
                  <img src={pencilIcon} alt="" width={16} height={16} />
                </button>
              )}
            </span>
            <span className="checkin-summary__label">present</span>
          </div>
        )}
        <div className="checkin-summary__stat">
          <span className="checkin-summary__value">{summary.checkin_count}</span>
          <span className="checkin-summary__label">checked in</span>
        </div>
      </div>
      {summary.checkins_exceed_present && (
        <p className="notice">
          More check-ins than people present: shares are counted from the {summary.checkin_count}{' '}
          check-ins.
        </p>
      )}
      <hr className="checkin-summary__divider" />
      {factors.length === 0 ? (
        <p className="muted">Nobody reported discomfort, low energy or poor sleep.</p>
      ) : (
        <ul className="checkin-factors">
          {factors.map((factor) => (
            <li key={factor.key} className="checkin-factor">
              <span className="checkin-factor__row">
                <span className="checkin-factor__label">{factor.label}</span>
                <span className="checkin-factor__count">
                  {factor.count} of {base}
                </span>
              </span>
              <span className="checkin-factor__bar" aria-hidden="true">
                <span
                  className={`checkin-factor__value checkin-factor__value--${factor.kind}`}
                  style={{ width: `${Math.min(100, (factor.count / base) * 100)}%` }}
                />
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
