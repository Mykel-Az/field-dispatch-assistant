import { useEffect, useRef, useState } from 'react';
import { ui } from '../../shared/ui';

interface Props {
  /** "incomplete": ran out of time or parts. "not_viable": it cannot be done at all. */
  kind?: 'incomplete' | 'not_viable';
  jobTitle: string;
  busy: boolean;
  error: string;
  /** `followUp` is the day it will be done (YYYY-MM-DD); empty for "can't be done". */
  onSend: (reason: string, followUp: string) => void;
  onClose: () => void;
}

const isoDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const today = () => isoDay(new Date());
const tomorrow = () => isoDay(new Date(Date.now() + 24 * 3600 * 1000));

/**
 * Why the job could not be finished. The reason is required: the dispatcher reads it
 * on the job's history when deciding what to do next. Nothing is sent until the
 * button; both buttons are disabled while sending so a second tap cannot repeat it.
 */
export default function ReasonDialog({ kind = 'incomplete', jobTitle, busy, error, onSend, onClose }: Props) {
  const notViable = kind === 'not_viable';
  const [reason, setReason] = useState('');
  const [missing, setMissing] = useState(false);
  const [followUp, setFollowUp] = useState(tomorrow);
  const field = useRef<HTMLTextAreaElement>(null);
  const closing = useRef(onClose);
  useEffect(() => {
    closing.current = onClose;
  });

  // Escape closes (unless sending); the page behind does not scroll; focus returns.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    field.current?.focus();
    return () => {
      document.body.style.overflow = overflow;
      opener?.focus?.();
    };
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && !busy && closing.current();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [busy]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!reason.trim()) {
      setMissing(true);
      return;
    }
    if (!notViable && !followUp) {
      setMissing(true);
      return;
    }
    onSend(reason.trim(), notViable ? '' : followUp);
  }

  return (
    <div className="fixed inset-0 z-[1000] flex items-end justify-center bg-ink/60 sm:items-center sm:p-6">
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="reason-title"
        onSubmit={submit}
        className="grid w-full max-w-md gap-3 rounded-t-card bg-surface p-5 shadow-xl sm:rounded-card"
      >
        <h2 id="reason-title" className="text-lg font-bold">
          {notViable ? 'This job can’t be done?' : 'Couldn’t finish this job?'}
        </h2>
        <p className={ui.muted}>
          “{jobTitle}” is reported to the dispatcher as {notViable ? 'not possible' : 'incomplete'}, and they decide what happens next. Tell them what happened.
        </p>
        <label className={ui.label}>
          What went wrong
          <textarea
            ref={field}
            className={`${ui.input} min-h-28`}
            value={reason}
            maxLength={500}
            disabled={busy}
            aria-invalid={missing}
            onChange={(e) => {
              setReason(e.target.value);
              setMissing(false);
            }}
          />
        </label>
        {!notViable && (
          <label className={ui.label}>
            Day it will be done
            <input
              type="date"
              className={ui.input}
              value={followUp}
              min={today()}
              disabled={busy}
              onChange={(e) => setFollowUp(e.target.value)}
            />
          </label>
        )}
        {missing && (
          <p role="alert" className={ui.error}>
            {!reason.trim() ? 'Say what went wrong.' : 'Pick the day it will be done.'}
          </p>
        )}
        {error && <p role="alert" className={ui.error}>{error}</p>}
        <div className="grid gap-2">
          <button type="submit" className={`${ui.btnDanger} min-h-14 text-base`} disabled={busy}>
            {busy ? 'Sending…' : 'Tell the dispatcher'}
          </button>
          <button type="button" className={`${ui.btnSmall} min-h-14 text-base`} disabled={busy} onClick={onClose}>
            Keep working
          </button>
        </div>
      </form>
    </div>
  );
}
