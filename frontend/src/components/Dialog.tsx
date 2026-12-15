// Modal dialog: a bottom sheet on phones, a centred dialog on wider screens
// (design: "Bottom sheets on mobile ... on desktop the same content is a
// centred dialog"). The page behind is dimmed; Escape and the backdrop close
// it; the focus moves into the dialog and back to where it was on close.
import { useEffect, useId, useRef, type ReactNode } from 'react';

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** full screen on phones (the exercise picker) instead of a sheet */
  fullScreen?: boolean;
  /** extra content next to the title (e.g. a count) */
  titleExtra?: ReactNode;
}

export function Dialog({ title, onClose, children, fullScreen = false, titleExtra }: Props) {
  const titleId = useId();
  const box = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    box.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onCloseRef.current();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      before?.focus?.();
    };
  }, []);

  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        ref={box}
        className={fullScreen ? 'dialog dialog--full' : 'dialog'}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <div className="dialog__head">
          <h2 id={titleId} className="dialog__title">
            {title}
          </h2>
          {titleExtra}
          <button
            type="button"
            className="icon-button dialog__close"
            aria-label="Close"
            onClick={onClose}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
