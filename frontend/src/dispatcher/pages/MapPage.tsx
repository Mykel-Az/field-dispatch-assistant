import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import LiveView from './LiveView';
import { fetchJob, fetchMapJobs, fetchTechnicians, type MapPin } from '../../shared/api/client';
import type { JobDetail, Technician } from '../../shared/api/models';
import JobFilterBar from '../../shared/components/JobFilterBar';
import StatusBadge from '../../shared/components/StatusBadge';
import StatusPin from '../../shared/components/StatusPin';
import { NO_FILTERS, readFilters, writeFilters } from '../../shared/filters';
import JobTags from '../../shared/components/JobTags';
import { formatWhen, placeLine } from '../../shared/jobTime';
import JobsMap from '../../shared/map/JobsMap';
import { selectedRouteLines } from '../../shared/map/routeLines';
import { useOffice } from '../../shared/map/useOffice';
import { isJobStatus, JOB_STATUSES, STATUS_META } from '../../shared/status';
import { useOrgTimezone } from '../../shared/useOrgTimezone';
import { usePolling } from '../../shared/usePolling';
import { FROM_MAP } from '../../shared/useBack';
import { ui } from '../../shared/ui';

const clock = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });

function PinsView() {
  useOrgTimezone();
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => readFilters(params), [params]);

  const [pins, setPins] = useState<MapPin[]>([]);
  const [truncated, setTruncated] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [failed, setFailed] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<JobDetail | null>(null);
  const [detailError, setDetailError] = useState(false);
  const latest = useRef(0);
  const office = useOffice();
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  useEffect(() => {
    fetchTechnicians().then(setTechnicians).catch(() => setTechnicians([])); // colours only: the map still works without
  }, []);
  // Pins only by default; a technician's route appears when that technician is picked.
  const routes = useMemo(
    () => selectedRouteLines(filters.technicians, pins, technicians, office),
    [filters.technicians, pins, technicians, office],
  );
  const canShowRoutes = pins.some((p) => p.sequence_position !== null);

  const refresh = useCallback(async () => {
    const mine = ++latest.current; // a slow older answer must not overwrite a newer one
    setRefreshing(true);
    try {
      const data = await fetchMapJobs(filters);
      if (mine !== latest.current) return;
      setPins(data.results);
      setTruncated(data.truncated);
      setUpdatedAt(new Date());
      setFailed(false);
    } catch {
      if (mine === latest.current) setFailed(true); // keep showing the last good pins
    } finally {
      if (mine === latest.current) {
        setLoaded(true);
        setRefreshing(false);
      }
    }
  }, [filters]);

  // Load now and whenever a filter changes; usePolling keeps it fresh after that
  // (every 30 s while visible, on tab focus, and after any job change by this user).
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount
    void refresh();
  }, [refresh]);
  usePolling(() => void refresh());

  // Show the selected job's details under the map; reload them with every refresh.
  useEffect(() => {
    if (selectedId === null) return;
    let live = true;
    fetchJob(selectedId)
      .then((j) => live && (setDetail(j), setDetailError(false)))
      .catch(() => live && setDetailError(true));
    return () => {
      live = false;
    };
  }, [selectedId, updatedAt]);

  function changeFilters(next: typeof filters) {
    setParams(writeFilters(params, next), { replace: true });
    setSelectedId(null);
    setDetail(null);
  }

  const counts = JOB_STATUSES.map((s) => [s, pins.filter((p) => p.status === s).length] as const);
  const shown = detail && detail.id === selectedId ? detail : null;

  return (
    <div>
      <JobFilterBar value={filters} onChange={changeFilters} onClear={() => changeFilters(NO_FILTERS)} />

      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2" aria-live="polite">
        <span className={ui.muted}>
          {failed
            ? 'Could not refresh. Showing the last update'
            : updatedAt
              ? `Last updated ${clock.format(updatedAt)}`
              : 'Loading…'}
          {failed && updatedAt ? ` from ${clock.format(updatedAt)}.` : ''}
        </span>
        <button className={ui.btnSmall} onClick={() => void refresh()} disabled={refreshing}>
          {refreshing ? 'Refreshing…' : failed ? 'Try again' : 'Refresh'}
        </button>
        {failed && <span role="alert" className={ui.error}>The server did not answer.</span>}
      </div>

      {truncated && (
        <p className={`${ui.notice} mb-3`}>Too many jobs to show at once. Narrow it down with the filters.</p>
      )}

      {loaded && pins.length === 0 && !failed && (
        <div className={`${ui.card} mb-3 text-center text-ink-muted`}>
          No located jobs{params.toString() ? ' for these filters' : ''}.{' '}
          <Link to="/jobs/new" className="text-brand hover:underline">Create a job</Link>
        </div>
      )}
      {(pins.length > 0 || office || !loaded || failed) && (
        <JobsMap pins={pins} selectedId={selectedId} onSelect={setSelectedId} office={office} routes={routes} />
      )}

      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-muted" aria-label="Pin colours">
        {counts.map(([s, n]) => (
          <li key={s} className="flex items-center gap-1.5">
            <StatusPin status={s} size={18} /> {STATUS_META[s].label} ({n})
          </li>
        ))}
        {office && (
          <li className="flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-block size-4 rounded bg-ink" /> Office
          </li>
        )}
        {routes.length === 0 && canShowRoutes && (
          <li>Pick a technician (and a day) in the filters to see their route.</li>
        )}
        {routes.length > 0 && (
          <li className="flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-block w-6 border-t-[3px] border-solid border-ink-muted" /> Planned route, in stop order
          </li>
        )}
      </ul>

      {selectedId !== null && (
        <div className={`${ui.card} mt-4`}>
          {detailError && !shown ? (
            <p className={ui.error}>Could not load this job.</p>
          ) : !shown ? (
            <p className={ui.muted}>Loading…</p>
          ) : (
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-bold">{shown.title}</h2>
                  {shown.is_urgent && (
                    <span className="rounded-full bg-danger-soft px-3 py-0.5 text-sm font-bold text-danger">Urgent</span>
                  )}
                  <JobTags job={shown} />
                  {isJobStatus(shown.status) && <StatusBadge status={shown.status} />}
                </div>
                <p className="mt-1">{shown.customer_name} · {shown.address}</p>
                <p className={ui.muted}>
                  {placeLine(shown)} · {formatWhen(shown)} ·{' '}
                  {shown.technician?.full_name ?? 'Not assigned'}
                </p>
              </div>
              <Link to={`/jobs/${shown.id}`} state={FROM_MAP} className={ui.btn + ' inline-flex items-center'}>Open job</Link>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** The Map page: pins for any day and filter, or the live picture of today. */
export default function MapPage() {
  const [params, setParams] = useSearchParams();
  const live = params.get('mode') === 'live';
  function choose(next: 'pins' | 'live') {
    const copy = new URLSearchParams(params);
    if (next === 'live') copy.set('mode', 'live');
    else copy.delete('mode');
    setParams(copy, { replace: true });
  }
  return (
    <section>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl font-bold tracking-tight">Map</h1>
        <div role="group" aria-label="Map mode" className="flex gap-2">
          <button className={live ? ui.btnSmall : ui.btn} aria-pressed={!live} onClick={() => choose('pins')}>
            Jobs
          </button>
          <button className={live ? ui.btn : ui.btnSmall} aria-pressed={live} onClick={() => choose('live')}>
            Live
          </button>
        </div>
      </div>
      {live ? <LiveView /> : <PinsView />}
    </section>
  );
}
