// Type tag of a recommendation (Figma "RecTag"): replacement, alternative or
// general advice, with its icon.
import { KIND_TAG, type CardKind } from '../utils/recommendationText';

function KindIcon({ kind }: { kind: CardKind }) {
  const common = {
    viewBox: '0 0 16 16',
    width: 14,
    height: 14,
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.5,
    strokeLinecap: 'round' as const,
    'aria-hidden': true,
  };
  if (kind === 'replacement') {
    return (
      <svg {...common}>
        <path d="M2.5 5.5h10l-2.5-2.5M13.5 10.5h-10l2.5 2.5" />
      </svg>
    );
  }
  if (kind === 'alternative') {
    return (
      <svg {...common}>
        <path d="M8 14V9M8 9 4 4M8 9l4-5M4 4v2.5M4 4h2.5M12 4v2.5M12 4H9.5" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <circle cx="8" cy="8" r="6" />
      <path d="M8 4.75v3.75M8 11v.25" />
    </svg>
  );
}

/** `short`: on a decided card, where the decision and Undo stand on the same line. */
export function RecTag({ kind, short = false }: { kind: CardKind; short?: boolean }) {
  return (
    <span className={`rec-tag rec-tag--${kind}`}>
      <KindIcon kind={kind} />
      {short && kind === 'replacement' ? 'Replacement' : KIND_TAG[kind]}
    </span>
  );
}
