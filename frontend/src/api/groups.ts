// Group history service (docs/api/reference/groups.md).
import type { GroupListItem, GroupSession, GroupSummary, Page } from '../types/api';
import { apiGet } from './client';

/** All groups, the most recently used first. */
export function listGroups(page: { limit: number; offset: number }): Promise<Page<GroupListItem>> {
  return apiGet<Page<GroupListItem>>('/groups', page);
}

export function getGroupSummary(name: string): Promise<GroupSummary> {
  return apiGet<GroupSummary>('/groups/summary', { group_name: name });
}

/** Completed classes of the group, latest first. */
export function listGroupSessions(
  name: string,
  page: { limit: number; offset: number },
): Promise<Page<GroupSession>> {
  return apiGet<Page<GroupSession>>('/groups/sessions', { group_name: name, ...page });
}
