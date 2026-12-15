// Page title row: the h1 of the page, an optional count next to it ("84 plans")
// and optional controls on the right.
import type { ReactNode } from 'react';

interface Props {
  title: string;
  count?: string;
  children?: ReactNode;
}

export function PageHeader({ title, count, children }: Props) {
  return (
    <div className="page-header">
      <h1 className="page-header__title">{title}</h1>
      {count && (
        <p className="page-header__count" aria-live="polite">
          {count}
        </p>
      )}
      {children && <div className="page-header__extra">{children}</div>}
    </div>
  );
}
