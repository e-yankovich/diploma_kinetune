// A filter pill: the visible text is the chosen option (or the filter name),
// and a transparent native select lies over it, so the pill is as wide as its
// text, while the keyboard, screen readers and the phone's own picker still
// work with a real select. Dark when a filter value is chosen.

export interface PillOption {
  value: string;
  label: string;
}

interface Props {
  label: string;
  value: string;
  options: PillOption[];
  onChange: (value: string) => void;
  /**
   * filter (default): an empty first option named like the filter, dark when set.
   * choice: always one of the options (e.g. the sort), shown as "Label: option", never dark.
   */
  kind?: 'filter' | 'choice';
  /** a lower pill with "Label option" (the plan target); the area to tap stays 44 px */
  compact?: boolean;
}

export function PillSelect({
  label,
  value,
  options,
  onChange,
  kind = 'filter',
  compact = false,
}: Props) {
  const chosen = options.find((o) => o.value === value)?.label;
  const shown =
    kind === 'choice' ? `${label}${compact ? '' : ':'} ${chosen ?? ''}` : (chosen ?? label);
  const active = kind === 'filter' && value !== '';
  const classes = ['pill-select'];
  if (active) classes.push('pill-select--active');
  if (compact) classes.push('pill-select--compact');
  return (
    <span className={classes.join(' ')}>
      <span className="pill-select__text" aria-hidden="true">
        {shown}
      </span>
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        {kind === 'filter' && <option value="">{label}</option>}
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </span>
  );
}
