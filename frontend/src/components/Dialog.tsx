// Modal dialog: a bottom sheet on phones, a centred dialog on wider screens
// (design: "Bottom sheets on mobile ... on desktop the same content is a
// centred dialog"). The page behind is dimmed; Escape and the backdrop close
// it. The focus moves into the dialog, Tab stays inside it, and on close the focus
// goes back to where it was.
import { useEffect, useId, useRef, type ReactNode } from 'react';

const FOCUSABLE =
  'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])';

/** Tab after the last control goes to the first one, Shift+Tab before the first to the last. */
function keepFocusInside(box: HTMLElement, event: KeyboardEvent): void {
  const controls = [...box.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (el) => el.checkVisibility?.() ?? true,
  );
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (!first) return;
  const active = document.activeElement;
  const outside = !box.contains(active);
  if (event.shiftKey && (outside || active === first || active === box)) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (outside || active === last)) {
    event.preventDefault();
    first.focus();
  }
}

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
      if (event.key === 'Tab' && box.current) keepFocusInside(box.current, event);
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
