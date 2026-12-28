// Texts and small rules of groups. A group is the free text name of a session;
// letter case and repeated spaces do not matter (the same rule as in the backend).
import type { AcceptedChange, GroupFactor } from '../types/api';
import type { FactorKind } from './sessionText';

/** GET /sessions/groups returns at most this many names. */
export const GROUP_SUGGESTIONS = 10;

const key = (name: string) => name.trim().replace(/\s+/g, ' ').toLowerCase();

export function sameGroup(a: string, b: string): boolean {
  return key(a) === key(b);
}

export function groupPath(name: string): string {
  return `/groups?name=${encodeURIComponent(name)}`;
}

const FACTOR: Record<GroupFactor['factor'], { label: string; kind: FactorKind }> = {
  discomfort: { label: 'Discomfort', kind: 'discomfort' },
  low_energy: { label: 'Low energy', kind: 'energy' },
  poor_sleep: { label: 'Poor sleep', kind: 'sleep' },
};

export function groupFactorLabel(factor: GroupFactor): string {
  return factor.name ?? FACTOR[factor.factor].label;
}

export function groupFactorKind(factor: GroupFactor): FactorKind {
  return FACTOR[factor.factor].kind;
}

/** "Pigeon → Figure Four", "Pigeon, or Figure Four", "Pigeon: gentler version" */
export function changeText(change: AcceptedChange): string {
  if (change.kind === 'replacement') {
    return `${change.exercise_name} → ${change.new_exercise_name}`;
  }
  if (change.kind === 'alternative') {
    return `${change.exercise_name}, or ${change.new_exercise_name}`;
  }
  return `${change.exercise_name}: fewer reps, smaller amplitude, slower pace`;
}
