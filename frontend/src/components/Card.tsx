// White (or glass) surface with a large radius; an optional title becomes an h2.
import type { ReactNode } from 'react';

interface Props {
  title?: ReactNode;
  glass?: boolean;
  className?: string;
  children: ReactNode;
}

export function Card({ title, glass = false, className, children }: Props) {
  const classes = ['card', glass ? 'card--glass' : '', className ?? ''].filter(Boolean).join(' ');
  return (
    <section className={classes}>
      {title && <h2 className="card__title">{title}</h2>}
      {children}
    </section>
  );
}
