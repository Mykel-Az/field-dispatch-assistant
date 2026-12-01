import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchLive, fetchTechnicians } from '../../shared/api/client';
import type { LiveDay, Technician } from '../../shared/api/models';
import { splitLocal } from '../../shared/jobTime';
import LiveMap from '../../shared/map/LiveMap';
import {
  buildLive,
  remainingColor,
  STATE_LABEL,
  travelledColor,
  type StopState,
} from '../../shared/map/liveModel';
import { ui } from '../../shared/ui';
import { usePolling } from '../../shared/usePolling';

const clock = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
});

/** Today as it stands, refreshed every 30 s: who is where, what is done, what is left. */
export default function LiveView() {
  const [day, setDay] = useState<LiveDay | null>(null);
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [failed, setFailed] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [only, setOnly] = useState<number | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    fetchTechnicians()
      .then(setTechnicians)
      .catch(() => setTechnicians([])); // colours only
  }, []);

  const refresh = useCallback(async () => {
    const mine = ++latest.current; // a slow older answer must not overwrite a newer one
    setRefreshing(true);
    try {
      const data = await fetchLive();
      if (mine !== latest.current) return;
      setDay(data);
      setUpdatedAt(new Date());
      setFailed(false);
    } catch {
      if (mine === latest.current) setFailed(true); // keep showing the last good picture
    } finally {
      if (mine === latest.current) setRefreshing(false);
    }
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount
    void refresh();
  }, [refresh]);
  usePolling(() => void refresh());

  const routes = useMemo(
    () => (day ? buildLive(day, technicians, only) : []),
    [day, technicians, only],
  );
  const selected = routes.find((r) => r.id === selectedId) ?? null;
  const office = day?.office ?? null;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2" aria-live="polite">
        <span className="rounded-full bg-brand px-3 py-0.5 text-sm font-bold text-white">
          Live · today
        </span>
        <span className={ui.muted}>
          {failed
            ? `Could not refresh. Showing the last update${updatedAt ? ` from ${clock.format(updatedAt)}` : ''}.`
            : updatedAt
              ? `Updated ${clock.format(updatedAt)}, refreshes every 30 seconds`
              : 'Loading…'}
        </span>
        <button className={ui.btnSmall} onClick={() => void refresh()} disabled={refreshing}>
          {refreshing ? 'Refreshing…' : failed ? 'Try again' : 'Refresh'}
        </button>
        <label className="flex items-center gap-2 text-sm">
          Technician
          <select
            className={ui.input}
            value={only ?? ''}
            onChange={(e) => {
              setOnly(e.target.value ? Number(e.target.value) : null);
              setSelectedId(null);
            }}
          >
            <option value="">All with jobs today</option>
            {day?.technicians.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className={`${ui.muted} mb-3`}>
        Positions come from what each technician did in the app (arrived, finished, reported), not
        from GPS.
      </p>

      {day && day.technicians.length === 0 ? (
        <div className={`${ui.card} text-center text-ink-muted`}>
          No technician has a located job today.
        </div>
      ) : (
        <LiveMap routes={routes} office={office} selectedId={selectedId} onSelect={setSelectedId} />
      )}

      <ul
        className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-muted"
        aria-label="Legend"
      >
        {(['done', 'tried', 'ongoing', 'next', 'todo'] as StopState[]).map((s) => (
          <li key={s}>
            <strong className="text-ink">
              {{ done: '✓', tried: '!', ongoing: '◉', next: '●', todo: '○' }[s]}
            </strong>{' '}
            {STATE_LABEL[s]}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block w-6 border-t-[6px] border-solid"
            style={{ borderColor: travelledColor('#0f766e') }}
          />
          Travelled
        </li>
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block w-6 border-t-[4px] border-solid"
            style={{ borderColor: remainingColor('#0f766e') }}
          />
          Still to go
        </li>
        <li>Square with initials: where the technician last logged an action</li>
      </ul>

      <ul className="mt-4 grid gap-2 sm:grid-cols-2" aria-label="Technicians">
        {routes.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              aria-pressed={selectedId === r.id}
              onClick={() => setSelectedId(selectedId === r.id ? null : r.id)}
              className={`${ui.card} flex w-full items-center gap-3 text-left ${selectedId === r.id ? 'ring-2 ring-ink' : ''}`}
            >
              <span
                aria-hidden="true"
                className="size-4 shrink-0 rounded"
                style={{ background: r.color }}
              />
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">{r.name}</span>
                <span className={`${ui.muted} block`}>
                  {r.done} of {r.stops.length} done
                  {r.position
                    ? ` · ${r.position.label}${r.position.at ? ` at ${splitLocal(r.position.at).time}` : ''}`
                    : ''}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>

      {selected && (
        <section className={`${ui.card} mt-4`} aria-label={`${selected.name}'s stops`}>
          <h2 className="mb-2 text-lg font-bold">{selected.name}: today’s stops</h2>
          <ol className="grid gap-2">
            {selected.stops.map((s, i) => (
              <li
                key={s.job_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line px-3 py-2"
              >
                <span>
                  <span className="font-semibold">
                    {i + 1}. {s.title}
                  </span>
                  <span className={`${ui.muted} block`}>
                    {STATE_LABEL[s.state as StopState]}
                    {s.completed_at
                      ? ` at ${splitLocal(s.completed_at).time}`
                      : s.arrived_at
                        ? ` since ${splitLocal(s.arrived_at).time}`
                        : s.estimated_arrival
                          ? `, expected ${splitLocal(s.estimated_arrival).time}`
                          : ''}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}
