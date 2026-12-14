// Page title row: the h1 of the page and optional controls next to it.
import type { ReactNode } from 'react';

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="page-header">
      <h1 className="page-header__title">{title}</h1>
      {children && <div className="page-header__extra">{children}</div>}
    </div>
  );
}
