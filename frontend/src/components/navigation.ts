// Main sections of the coach UI and the Back target of inner screens.
import libraryIcon from '../assets/icons/library.svg';
import plansIcon from '../assets/icons/plans.svg';
import rulesIcon from '../assets/icons/rules.svg';
import sessionsIcon from '../assets/icons/sessions.svg';

export interface Section {
  to: string;
  label: string;
  icon: string;
  /** path prefixes that belong to the section (for the active state) */
  paths: string[];
}

export const MAIN_SECTIONS: Section[] = [
  { to: '/sessions', label: 'Sessions', icon: sessionsIcon, paths: ['/sessions', '/groups'] },
  { to: '/plans', label: 'Plans', icon: plansIcon, paths: ['/plans'] },
  { to: '/library/exercises', label: 'Library', icon: libraryIcon, paths: ['/library'] },
  { to: '/rules', label: 'Rules', icon: rulesIcon, paths: ['/rules'] },
];

export function isInSection(pathname: string, section: Section): boolean {
  return section.paths.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Where Back goes when the screen was opened directly (no history in the app). */
export function parentPath(pathname: string): string {
  if (pathname.startsWith('/library/exercises/')) return '/library/exercises';
  if (pathname.startsWith('/plans/')) return '/plans';
  if (pathname === '/about') return '/settings';
  if (pathname === '/groups') return '/sessions?tab=groups';
  const classView = /^\/sessions\/(\d+)\/class$/.exec(pathname);
  if (classView) return `/sessions/${classView[1]}`;
  return '/sessions';
}
