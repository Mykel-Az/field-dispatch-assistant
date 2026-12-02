import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth/useAuth';
import { fetchDashboard } from '../../shared/api/client';
import type { Dashboard } from '../../shared/api/models';
import StatusBadge from '../../shared/components/StatusBadge';
import { usePolling } from '../../shared/usePolling';
import { ui } from '../../shared/ui';
import { addDays, hoursText, loadWidths, tilesFor } from '../dashboard/dashboardModel';
// TEMPORARILY HIDDEN: planner vs round-robin panel (ADR-030). Restore with the block below.
// import MetricsPanel from '../plan/MetricsPanel';
import { todayOnClock } from '../plan/planModel';

const dayName = (date: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', ...options }).format(
    new Date(`${date}T12:00:00Z`),
  );

export default function DashboardPage() {
  const { user } = useAuth();
  const today = todayOnClock(user?.organization.timezone);
  // The chosen day lives in the URL, so a link from the Plan page opens the same day.
  const [params, setParams] = useSearchParams();
  const asked = params.get('date') ?? '';
  const date = /^\d{4}-\d{2}-\d{2}$/.test(asked) ? asked : today;
  // Where the 7-day strip starts. It stays put while you click days inside it, and moves
  // only when you pick a day outside it (the date box, "Today", a link).
  const [stripStart, setStripStart] = useState(date);
  const inStrip = date >= stripStart && date <= addDays(stripStart, 6);
  const start = inStrip ? stripStart : date;
  const setDate = (next: string) => {
    const chosen = next || today;
    setStripStart(chosen >= start && chosen <= addDays(start, 6) ? start : chosen);
    setParams(next && next !== today ? { date: next } : {}, { replace: true });
  };

  const [data, setData] = useState<Dashboard | null>(null);
  const [failed, setFailed] = useState(false);

  const [reloads, setReloads] = useState(0);

  useEffect(() => {
    let current = true;
    void (async () => {
      try {
        const next = await fetchDashboard(date, start);
        if (current) {
          setData(next);
          setFailed(false);
        }
      } catch {
        if (current) setFailed(true);
      }
    })();
    return () => {
      current = false;
    };
  }, [date, start, reloads]);
  usePolling(() => setReloads((n) => n + 1));

  const tiles = data ? tilesFor(data) : [];
  const widths = data ? loadWidths(data.technicians.map((t) => t.minutes)) : [];

  return (
    <section className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Dashboard</h1>
          <p className={ui.muted}>
            {dayName(date, { weekday: 'long', month: 'long', day: 'numeric' })}
            {date === today ? ' (today)' : ''}
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className={ui.label}>
            Day
            <input
              type="date"
              className={ui.input}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </label>
          {date !== today && (
            <button type="button" className={ui.btnSmall} onClick={() => setDate(today)}>
              Today
            </button>
          )}
          <Link className={ui.btn} to={`/plan?date=${date}`}>
            Plan this day
          </Link>
        </div>
      </div>

      {failed && !data && (
        <p role="alert" className={ui.error}>
          Could not load the dashboard. Check your connection; it tries again on its own.
        </p>
      )}

      {data && (
        <>
          <ul
            className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6"
            aria-label="Jobs on this day"
          >
            {tiles.map((t) => (
              <li key={t.key} className={`${ui.card} relative overflow-hidden !p-4 pl-5`}>
                <span aria-hidden="true" className={`absolute inset-y-0 left-0 w-1.5 ${t.edge}`} />
                <p className="text-3xl font-bold tabular-nums">{t.value}</p>
                <p className="text-sm font-medium">{t.label}</p>
                {t.note && <p className={ui.muted}>{t.note}</p>}
              </li>
            ))}
          </ul>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className={ui.card} aria-labelledby="attention-title">
              <h2 id="attention-title" className="mb-3 text-lg font-bold">
                Needs a look
              </h2>
              {data.attention.length === 0 ? (
                <p className={ui.muted}>
                  {data.total === 0
                    ? 'No jobs on this day.'
                    : 'Nothing is waiting. Every job has a technician.'}
                </p>
              ) : (
                <ul className="grid gap-2">
                  {data.attention.map((job) => (
                    <li key={job.id}>
                      <Link
                        to={`/jobs/${job.id}`}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line px-3 py-2 hover:bg-canvas"
                      >
                        <span>
                          <span className="font-semibold">{job.title}</span>
                          <span className={`${ui.muted} block`}>{job.customer_name}</span>
                          {job.note && <span className="block text-sm font-medium text-warn-ink">{job.note}</span>}
                        </span>
                        <span className="flex items-center gap-2">
                          {job.priority === 'high' && (
                            <span className={ui.flag}>High priority</span>
                          )}
                          <StatusBadge status={job.status} />
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
              {data.counts.unassigned > data.attention.length && (
                <p className={`${ui.muted} mt-3`}>
                  <Link className="underline" to="/jobs">
                    See all jobs
                  </Link>
                </p>
              )}
            </section>

            <section className={ui.card} aria-labelledby="techs-title">
              <h2 id="techs-title" className="mb-3 text-lg font-bold">
                Technicians
              </h2>
              {data.technicians.length === 0 ? (
                <p className={ui.muted}>
                  No active technicians yet.{' '}
                  <Link className="underline" to="/technicians">
                    Add one
                  </Link>
                  .
                </p>
              ) : (
                <ul className="grid gap-3">
                  {data.technicians.map((t, i) => (
                    <li key={t.id}>
                      <div className="flex items-baseline justify-between gap-2 text-sm">
                        <span className="font-semibold">{t.name}</span>
                        <span className="text-ink-muted tabular-nums">
                          {t.jobs === 0
                            ? 'No jobs'
                            : `${t.done} of ${t.jobs} done · ${hoursText(t.minutes)} booked`}
                        </span>
                      </div>
                      <div className="mt-1 h-3 rounded bg-canvas" aria-hidden="true">
                        <div className="h-3 rounded bg-brand" style={{ width: `${widths[i]}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <section className={ui.card} aria-labelledby="week-title">
            <h2 id="week-title" className="mb-3 text-lg font-bold">
              The next 7 days
            </h2>
            <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
              {data.week.map((d) => (
                <li key={d.date}>
                  <button
                    type="button"
                    aria-pressed={d.date === date}
                    onClick={() => setDate(d.date)}
                    className={`w-full rounded-xl border-[1.5px] px-3 py-2 text-left ${
                      d.date === date
                        ? 'border-brand bg-brand-soft text-brand-ink'
                        : 'border-line-strong bg-surface hover:bg-canvas'
                    }`}
                  >
                    <span className="block text-sm font-semibold">
                      {dayName(d.date, { weekday: 'short', month: 'short', day: 'numeric' })}
                    </span>
                    <span className="block text-sm tabular-nums">
                      {d.jobs} {d.jobs === 1 ? 'job' : 'jobs'}
                    </span>
                    <span
                      className={`block text-sm tabular-nums ${d.unassigned ? 'font-bold text-warn-ink' : 'text-ink-muted'}`}
                    >
                      {d.unassigned ? `${d.unassigned} waiting` : '—'}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>

          {/* TEMPORARILY HIDDEN: planner vs round-robin panel (ADR-030). Also restore the import
              above and the test "holds the planner-vs-round-robin comparison".
          <div className={ui.card}>
            <MetricsPanel
              date={date}
              refreshKey={data}
              whenEmpty="Once jobs are planned for this day, this shows how the planner did against dealing them out round-robin."
            />
          </div>
          */}
        </>
      )}
    </section>
  );
}
