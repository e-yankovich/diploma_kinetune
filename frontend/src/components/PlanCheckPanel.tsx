// The plan check (US2.2): warnings with a short title by the rule's meaning,
// the API's message and "Show in plan"; then the rules that passed. No rule
// codes (decided 15 Dec 2026). Warnings never block anything.
import type { PlanDetail, PlanWarning } from '../types/api';
import { plural } from '../utils/format';
import { itemPlaces, PLAN_CHECK_RULES, RULE_TITLE, WARNING_TITLE } from '../utils/planBuilder';

interface Props {
  plan: PlanDetail | null;
  warnings: PlanWarning[] | null;
  hasItems: boolean;
  onShow: (warning: PlanWarning) => void;
  /** the panel heading level: 2 in the side panel; the sheet has its own title */
  withTitle?: boolean;
}

export function PlanCheckPanel({ plan, warnings, hasItems, onShow, withTitle = true }: Props) {
  const failed = new Set(warnings?.map((w) => w.rule_id) ?? []);
  const passed = PLAN_CHECK_RULES.filter((rule) => !failed.has(rule));
  return (
    <div className="plan-check" aria-live="polite">
      {withTitle && (
        <h2 className="plan-check__title">
          Plan check
          {warnings !== null && warnings.length > 0 && (
            <span className="chip chip--keep-in-mind">{plural(warnings.length, 'warning')}</span>
          )}
        </h2>
      )}
      {!hasItems || warnings === null ? (
        <p className="muted">Add exercises to see the plan check.</p>
      ) : (
        <>
          <p className="muted">Warnings don’t block anything — you decide.</p>
          {warnings.length === 0 && <p className="plan-check__ok">✓ No issues found</p>}
          <ul className="plan-check__warnings">
            {warnings.map((warning, index) => (
              <li key={`${warning.rule_id}-${index}`} className="warning-card">
                <h3 className="warning-card__title">
                  <span aria-hidden="true">⚠ </span>
                  {WARNING_TITLE[warning.rule_id] ?? 'Plan check'}
                </h3>
                <p>{warning.message}</p>
                {warning.item_ids.length > 0 && (
                  <div className="warning-card__foot">
                    <span className="warning-card__place">
                      {itemPlaces(plan, warning.item_ids)}
                    </span>
                    <button type="button" className="link-button" onClick={() => onShow(warning)}>
                      Show in plan
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          <h3 className="plan-check__passed-title">Passed · {plural(passed.length, 'rule')}</h3>
          <ul className="plan-check__passed">
            {passed.map((rule) => (
              <li key={rule}>
                <span aria-hidden="true">✓ </span>
                {RULE_TITLE[rule]}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
