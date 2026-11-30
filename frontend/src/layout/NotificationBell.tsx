import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  fetchNotifications,
  markNotificationsRead,
  type Notifications,
} from '../shared/api/client';
import { usePolling } from '../shared/usePolling';
import { ui } from '../shared/ui';
import { agoText, notificationText } from './notificationText';

/**
 * The bell for dispatchers: a red dot while something a technician did in the field is
 * unread. Opening the list shows what changed, grouped by job (the new ones marked), and
 * clears the dot. The list itself stays: it is the last week of field changes.
 */
export default function NotificationBell() {
  const [data, setData] = useState<Notifications | null>(null);
  const [open, setOpen] = useState(false);
  // What was unread when the list was opened, so new items stay marked while you read.
  const [fresh, setFresh] = useState<Set<number>>(new Set());
  const box = useRef<HTMLDivElement>(null);

  const refresh = useCallback(() => {
    fetchNotifications()
      .then(setData)
      .catch(() => undefined); // a missed poll is not worth a message
  }, []);
  useEffect(() => refresh(), [refresh]);
  usePolling(refresh);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open]);

  async function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (data && data.unread > 0) {
      setFresh(
        new Set(data.groups.flatMap((g) => g.items.filter((i) => i.unread).map((i) => i.id))),
      );
      setData({ ...data, unread: 0 }); // the dot goes at once
      try {
        await markNotificationsRead();
      } catch {
        refresh(); // not saved: the dot comes back rather than lying
      }
    }
  }

  const unread = data?.unread ?? 0;
  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        className="relative grid size-11 place-items-center rounded-xl border-[1.5px] border-line-strong bg-surface"
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-expanded={open}
        onClick={() => void toggle()}
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 20 20"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M5 8a5 5 0 0 1 10 0c0 5 2 6 2 6H3s2-1 2-6M8.5 17a1.7 1.7 0 0 0 3 0" />
        </svg>
        {unread > 0 && (
          <span
            data-testid="unread-dot"
            className="absolute right-2 top-2 size-2.5 rounded-full bg-red-600 ring-2 ring-surface"
          />
        )}
      </button>
      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          className="absolute right-0 z-40 mt-2 max-h-[70vh] w-[min(22rem,calc(100vw-2rem))] overflow-auto rounded-card border border-line bg-surface p-3 shadow-xl"
        >
          <h2 className="mb-2 text-base font-bold">From the field</h2>
          {!data || data.groups.length === 0 ? (
            <p className={ui.muted}>
              Nothing yet. When a technician arrives, finishes or cannot finish a job, it shows
              here.
            </p>
          ) : (
            <ul className="grid gap-3">
              {data.groups.map((g) => (
                <li key={g.job_id}>
                  <Link
                    className="font-semibold text-brand-ink underline"
                    to={`/jobs/${g.job_id}`}
                    onClick={() => setOpen(false)}
                  >
                    {g.job_title}
                  </Link>
                  <ul className="mt-1 grid gap-1">
                    {g.items.map((i) => (
                      <li
                        key={i.id}
                        className={`rounded-lg px-2 py-1 text-sm ${fresh.has(i.id) ? 'bg-brand-soft' : ''}`}
                      >
                        {notificationText(i.kind, i.technician, i.reason)}
                        <span className={`${ui.muted} block`}>{agoText(i.at)}</span>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
