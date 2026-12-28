// The Groups tab of the sessions home: every group name used in a session, the
// most recently used first, 20 at a time; a group opens its history (US6.2).
import { Link } from 'react-router-dom';
import { listGroups } from '../api/groups';
import { PAGE_SIZE } from '../api/exercises';
import { usePagedList } from '../hooks/usePagedList';
import type { GroupListItem } from '../types/api';
import { formatDay, plural } from '../utils/format';
import { groupPath } from '../utils/groupText';
import { Button } from './Button';
import { SkeletonRows } from './Skeleton';
import { StateMessage } from './StateMessage';

const load = (offset: number) => listGroups({ limit: PAGE_SIZE, offset });

/** "6 classes · last Tue, 15 Dec · next Tue, 22 Dec" */
function factsText(group: GroupListItem): string {
  const facts = [
    group.class_count === 0
      ? 'No completed classes yet'
      : plural(group.class_count, 'completed class', 'completed classes'),
  ];
  if (group.last_class_at) facts.push(`last ${formatDay(group.last_class_at)}`);
  if (group.next_session_at) facts.push(`next ${formatDay(group.next_session_at)}`);
  return facts.join(' · ');
}

export function GroupList() {
  const groups = usePagedList(load, 'groups');
  if (groups.loading) return <SkeletonRows />;
  if (groups.error) {
    return (
      <StateMessage
        kind="error"
        title="The groups could not be loaded"
        message={groups.error.userMessage}
        onRetry={groups.reload}
      />
    );
  }
  if (groups.items.length === 0) {
    return (
      <StateMessage
        title="No groups yet"
        message="A group appears here when you create a session for it."
      />
    );
  }
  const left = (groups.total ?? 0) - groups.items.length;
  return (
    <>
      <ul className="group-classes" aria-label="Groups">
        {groups.items.map((group) => (
          <li key={group.group_name}>
            <Link to={groupPath(group.group_name)} className="card group-row">
              <span>
                <span className="group-row__name">{group.group_name}</span>{' '}
                <span className="muted">{factsText(group)}</span>
              </span>
              <span aria-hidden="true">›</span>
            </Link>
          </li>
        ))}
      </ul>
      {groups.hasMore && (
        <div className="show-more">
          <Button variant="secondary" disabled={groups.loadingMore} onClick={groups.loadMore}>
            {groups.loadingMore ? 'Loading…' : `Show more · ${left} left`}
          </Button>
        </div>
      )}
    </>
  );
}
