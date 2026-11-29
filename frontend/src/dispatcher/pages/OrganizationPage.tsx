import { useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../../auth/useAuth';
import { fetchOrganization, lookupAddress, updateOrganization } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import { US_TIMEZONES, type Organization } from '../../shared/api/models';
import { setOrgTimezone } from '../../shared/jobTime';
import { ui } from '../../shared/ui';
import OfficeSpotDialog from '../components/OfficeSpotDialog';
import { useAiStatus } from '../components/useAiEnabled';

const hhmm = (t: string | null) => (t ? t.slice(0, 5) : '');
const num = (s: string) => (s.trim() === '' ? null : Number(s));

export default function OrganizationPage() {
  const { user, refreshUser } = useAuth();
  const canEdit = user?.role === 'head_dispatcher';
  const [org, setOrg] = useState<Organization | null>(null);
  const [form, setForm] = useState({ name: '', email: '', phone: '', address: '', lat: '', lng: '', work_start: '', work_end: '', timezone: 'America/Chicago', max_jobs: '3', strategy: 'balanced', ai_intake: true, ai_explain: true });
  const ai = useAiStatus();
  // Where the address search stands: not asked since the address changed, found, or not found.
  const [place, setPlace] = useState<{ state: 'saved' | 'unchecked' | 'found' | 'missing'; label?: string }>({ state: 'saved' });
  const [mapOpen, setMapOpen] = useState(false);
  const [checking, setChecking] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  function apply(o: Organization) {
    setOrg(o);
    setForm({
      name: o.name, email: o.email ?? '', phone: o.phone ?? '', address: o.address ?? '',
      lat: o.lat === null ? '' : String(o.lat), lng: o.lng === null ? '' : String(o.lng),
      work_start: hhmm(o.work_start), work_end: hhmm(o.work_end), timezone: o.timezone,
      max_jobs: String(o.max_jobs_per_tech_per_day), strategy: o.scoring_strategy,
      ai_intake: o.ai_intake_enabled, ai_explain: o.ai_explain_enabled,
    });
    setPlace({ state: 'saved' });
  }

  useEffect(() => {
    fetchOrganization().then(apply).catch((e) => setErrors({ _: e instanceof ApiError ? e.message : 'Could not load.' }));
  }, []);

  /** Look the address up. Returns the place found (and puts it in the form), or null. */
  async function findAddress(): Promise<{ lat: number; lng: number } | null> {
    setChecking(true);
    try {
      const r = await lookupAddress(form.address.trim(), '');
      if (r.status !== 'failed' && r.lat !== null && r.lng !== null) {
        setForm((f) => ({ ...f, lat: String(r.lat), lng: String(r.lng) }));
        setPlace({ state: 'found', label: r.label || 'that address' });
        return { lat: r.lat, lng: r.lng };
      }
    } catch {
      // treated like "not found": the map is always the way out
    } finally {
      setChecking(false);
    }
    setPlace({ state: 'missing' });
    return null;
  }

  async function onSave(e: FormEvent) {
    e.preventDefault();
    if (!org) return;
    let spot = { lat: num(form.lat), lng: num(form.lng) };
    if (place.state === 'unchecked') {
      const found = await findAddress();
      if (!found) {
        setErrors({ address: 'We could not find that address. Place your workstation on the map.' });
        return;
      }
      spot = found;
    }
    setBusy(true);
    setErrors({});
    setMessage('');
    try {
      const saved = await updateOrganization({
        version: org.version,
        name: form.name,
        email: form.email,
        phone: form.phone,
        address: form.address,
        lat: spot.lat,
        lng: spot.lng,
        work_start: form.work_start || null,
        work_end: form.work_end || null,
        timezone: form.timezone,
        max_jobs_per_tech_per_day: Number(form.max_jobs),
        scoring_strategy: form.strategy as Organization['scoring_strategy'],
        ai_intake_enabled: form.ai_intake,
        ai_explain_enabled: form.ai_explain,
      });
      apply(saved);
      setOrgTimezone(saved.timezone); // every screen redraws its times on the new clock
      // Keep the signed-in user's copy in step, or the next render would restore the old zone.
      await refreshUser().catch(() => undefined);
      setMessage('Saved.');
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && (err.body as { code?: string })?.code === 'timezone_locked') {
        // The server's message says how many jobs are in the way. The form keeps the user's edit; the
        // saved zone (and every screen's clock) is unchanged.
        setErrors({ timezone: err.message });
      } else if (err instanceof ApiError && err.status === 409) {
        // Someone else saved first: show their version, keep the user informed. Race condition/concurrency
        setErrors({ _: 'Someone else changed these settings. The latest values are loaded; re-apply your edit.' });
        fetchOrganization().then(apply).catch(() => undefined);
      } else {
        setErrors(err instanceof ApiError ? { ...err.fieldErrors, _: err.message } : { _: 'Could not reach the server.' });
      }
    } finally {
      setBusy(false);
    }
  }

  if (!org) return <p className={ui.centerNote}>{errors._ || 'Loading…'}</p>;

  const f = (k: Exclude<keyof typeof form, 'ai_intake' | 'ai_explain'>, label: string, type = 'text', extra: object = {}) => (
    <label className={ui.label}>
      {label}
      <input className={ui.input} type={type} value={form[k]} disabled={!canEdit} onChange={(e) => setForm({ ...form, [k]: e.target.value })} {...extra} />
      {errors[k] && <span className={ui.error}>{errors[k]}</span>}
    </label>
  );

  return (
    <section className={ui.card}>
      <h1 className={ui.h1}>Settings</h1>
      {!org.is_configured && (
        <p className={`${ui.notice} mb-4`}>Finish setting up: add the office address, location and working hours so jobs can be scheduled.</p>
      )}
      <form onSubmit={onSave} className={ui.form}>
        {f('name', 'Company name')}
        {f('email', 'Contact email', 'email')}
        {f('phone', 'Phone')}
        <label className={ui.label}>
          Address
          <input
            className={ui.input}
            value={form.address}
            disabled={!canEdit}
            onChange={(e) => {
              setForm({ ...form, address: e.target.value });
              setPlace({ state: e.target.value.trim() === (org.address ?? '').trim() ? 'saved' : 'unchecked' });
            }}
          />
          {errors.address && <span role="alert" className={ui.error}>{errors.address}</span>}
        </label>
        <div className="grid gap-2" aria-live="polite">
          <p className={ui.muted}>
            {place.state === 'found' && `Found: ${place.label}.`}
            {place.state === 'missing' && 'We could not find that address. Place your workstation on the map instead.'}
            {place.state === 'unchecked' && 'The address changed. Find it on the map before saving.'}
            {place.state === 'saved' && (form.lat !== '' ? 'Your workstation location is set.' : 'No location yet. Find your address, or place it on the map.')}
          </p>
          {canEdit && (
            <div className="flex flex-wrap gap-2">
              <button type="button" className={ui.btnSmall} disabled={checking || !form.address.trim()} onClick={() => void findAddress()}>
                {checking ? 'Looking…' : 'Find this address'}
              </button>
              <button type="button" className={ui.btnSmall} onClick={() => setMapOpen(true)}>
                {place.state === 'missing' ? 'Place it on the map' : 'Set on the map'}
              </button>
            </div>
          )}
        </div>
        {mapOpen && (
          <OfficeSpotDialog
            address={form.address}
            current={form.lat !== '' && form.lng !== '' ? { lat: Number(form.lat), lng: Number(form.lng) } : null}
            onClose={() => setMapOpen(false)}
            onUse={(spot) => {
              setForm({ ...form, lat: String(spot.lat), lng: String(spot.lng) });
              setPlace({ state: 'found', label: 'the spot you placed on the map' });
              setMapOpen(false);
            }}
          />
        )}
        <label className={ui.label}>
          Time zone
          <select
            className={ui.input}
            value={form.timezone}
            disabled={!canEdit}
            onChange={(e) => setForm({ ...form, timezone: e.target.value })}
          >
            {US_TIMEZONES.map((z) => (
              <option key={z.value} value={z.value}>{z.label}</option>
            ))}
          </select>
          <span className="text-sm font-normal text-ink-muted">
            Every job time and working hour is on this clock, whatever zone your computer is in. It cannot be
            changed while a job is assigned or in progress.
          </span>
          {errors.timezone && <span role="alert" className={ui.error}>{errors.timezone}</span>}
        </label>
        <div className={ui.row}>
          {f('work_start', 'Working day starts', 'time')}
          {f('work_end', 'Working day ends', 'time')}
        </div>
        <h2 className={ui.h2}>Planning</h2>
        <label className={ui.label}>
          Most jobs per technician per day
          <input
            className={ui.input}
            type="number"
            min={1}
            max={10}
            step={1}
            value={form.max_jobs}
            disabled={!canEdit}
            onChange={(e) => setForm({ ...form, max_jobs: e.target.value })}
          />
          <span className="text-sm font-normal text-ink-muted">
            The planner never gives a technician more than this on one day. Urgent jobs can go over it when no one
            else can take them in time. Assigning by hand is not limited, but warns you.
          </span>
          {errors.max_jobs_per_tech_per_day && <span className={ui.error}>{errors.max_jobs_per_tech_per_day}</span>}
        </label>
        <label className={ui.label}>
          How the planner chooses a technician
          <select
            className={ui.input}
            value={form.strategy}
            disabled={!canEdit}
            onChange={(e) => setForm({ ...form, strategy: e.target.value })}
          >
            <option value="balanced">Balanced: shorter drives, even workload, on-time arrivals</option>
            <option value="nearest">Nearest: the closest technician who can make it</option>
          </select>
          {errors.scoring_strategy && <span className={ui.error}>{errors.scoring_strategy}</span>}
        </label>
        <h2 className={ui.h2}>AI assist</h2>
        {ai?.enabled ? (
          <>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.ai_intake}
                disabled={!canEdit}
                onChange={(e) => setForm({ ...form, ai_intake: e.target.checked })}
              />
              <span>
                <strong>Suggest job details</strong> from the problem description on the new-job form.
                You always check and save it yourself.
              </span>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.ai_explain}
                disabled={!canEdit}
                onChange={(e) => setForm({ ...form, ai_explain: e.target.checked })}
              />
              <span>
                <strong>Explain the plan</strong> in plain words (the day summary). With this off the
                standard wording is used. The planner decides either way.
              </span>
            </label>
          </>
        ) : (
          <p className={ui.muted}>AI assist is not switched on for this server, so there is nothing to set here.</p>
        )}
        {errors._ && <p role="alert" className={ui.error}>{errors._}</p>}
        {message && <p role="status">{message}</p>}
        {canEdit ? <button className={ui.btn} disabled={busy}>{busy ? 'Saving…' : 'Save'}</button> : <p className={ui.muted}>Only a head dispatcher can edit these settings.</p>}
      </form>
    </section>
  );
}