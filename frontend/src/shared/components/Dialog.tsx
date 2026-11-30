import { useEffect, useId, useRef, type ReactNode } from 'react';

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/**
 * A window over the page for a form that is bigger than a row: Escape closes, the page
 * behind does not scroll, focus moves in and returns to the button that opened it.
 * It does not close on a click outside, so a half-filled form is not lost by accident.
 */
export default function Dialog({ title, onClose, children }: Props) {
  const panel = useRef<HTMLDivElement>(null);
  const closing = useRef(onClose);
  const titleId = useId();
  useEffect(() => {
    closing.current = onClose;
  });

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && closing.current();
    document.addEventListener('keydown', onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const first = panel.current?.querySelector<HTMLElement>('input, select, textarea, button');
    (first ?? panel.current)?.focus();
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
      opener?.focus?.();
    };
  }, []);

  return (
    <div className="fixed inset-0 z-[1000] flex items-stretch justify-center bg-ink/60 sm:items-center sm:p-6">
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className="flex max-h-full w-full max-w-xl flex-col bg-surface shadow-xl outline-none sm:rounded-card"
      >
        <h2 id={titleId} className="border-b border-line px-5 py-4 text-lg font-bold">
          {title}
        </h2>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
      </div>
    </div>
  );
}
