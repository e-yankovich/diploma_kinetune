// Texts of the class view (Figma "10 · Class view"): what the coach reads during
// the class. No participant data (US5.2 AC1).
import type { ClassExercise, Side } from '../types/api';
import { plural } from './format';
import { formatTime } from './sessionTime';

/** A ready class is completed by itself this long after its planned end (the backend's rule). */
export const AUTO_COMPLETE_MINUTES = 15;

export const SIDE_TEXT: Record<Side, string> = {
  both: 'Alternating',
  left: 'Left',
  right: 'Right',
};

/** "Symmetric" for a symmetric exercise, otherwise the side of the item. */
export function sideText(exercise: ClassExercise, side: Side): string {
  return exercise.is_symmetric ? 'Symmetric' : SIDE_TEXT[side];
}

/** "45 s", "2 min", "1 min 30 s" */
export function durationText(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s === 0 ? `${m} min` : `${m} min ${s} s`;
}

/** The line under an exercise: "10 reps · 40 s · Alternating". */
export function classFactsText(
  exercise: ClassExercise,
  side: Side,
  reps: number,
  seconds: number,
): string {
  return [plural(reps, 'rep'), durationText(seconds), sideText(exercise, side)].join(' · ');
}

/** "If you don’t, it finishes automatically at 20:00" (planned end + 15 min). */
export function autoFinishText(endsAt: string): string {
  const at = new Date(new Date(endsAt).getTime() + AUTO_COMPLETE_MINUTES * 60_000).toISOString();
  return `If you don’t, it finishes automatically at ${formatTime(at)}`;
}
