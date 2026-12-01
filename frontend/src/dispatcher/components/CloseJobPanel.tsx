import { useState, type FormEvent } from 'react';
import { closeJob, setFollowUp } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import type { JobDetail } from '../../shared/api/models';
import { notifyJobsChanged } from '../../shared/usePolling';
import { ui } from '../../shared/ui';

const isoDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const today = () => isoDay(new Date());
const tomorrow = () => isoDay(new Date(Date.now() + 24 * 3600 * 1000));

interface Props {
  job: JobDetail;
  onChanged: (job: JobDetail) => void;
}

/**
 * Ongoing job the technician never closed (phone died, forgot): the dispatcher says how it
 * ended, so the technician is free to start the next job. Incomplete needs a reason and a day.
 */
export function CloseJobPanel({ job, onChanged }: Props) {
  const [open, setOpen] = useState(false);
  const [outcome, setOutcome] = useState<'completed' | 'incomplete'>('completed');
  const [reason, setReason] = useState('');
  const [date, setDate] = useState(tomorrow);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (outcome === 'incomplete' && !reason.trim()) {
      setError('Say what happened.');
      return;
    }
    if (outcome === 'incomplete' && !date) {
      setError('Pick the day it will be done.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const next = await closeJob(job.id, {
        version: job.version,
        outcome,
        ...(outcome === 'incomplete' ? { reason: reason.trim(), follow_up_date: date } : {}),
      });
      notifyJobsChanged();
      onChanged(next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not close the job.');
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button className={`${ui.btn} justify-self-start`} onClick={() => setOpen(true)}>
        Close job
      </button>
    );
  }
  return (
    <form onSubmit={submit} className="grid gap-3 rounded-xl border border-line p-4">
      <fieldset className="grid gap-2">
        <legend className={ui.label}>How did it end?</legend>
        <label className="flex items-center gap-2">
          <input
            type="radio"
            name="outcome"
            checked={outcome === 'completed'}
            onChange={() => setOutcome('completed')}
          />
          Work was finished
        </label>
        <label className="flex items-center gap-2">
          <input
            type="radio"
            name="outcome"
            checked={outcome === 'incomplete'}
            onChange={() => setOutcome('incomplete')}
          />
          Not finished
        </label>
      </fieldset>
      {outcome === 'incomplete' && (
        <>
          <label className={ui.label}>
            What happened
            <textarea
              className={ui.input}
              rows={2}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <label className={ui.label}>
            Day it will be done
            <input
              type="date"
              className={ui.input}
              min={today()}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </label>
        </>
      )}
      {error && (
        <p role="alert" className={ui.error}>
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button className={ui.btn} disabled={busy}>
          {busy ? 'Closing…' : 'Close job'}
        </button>
        <button type="button" className={ui.btnSmall} onClick={() => setOpen(false)}>
          Not now
        </button>
      </div>
    </form>
  );
}

/** Shows the day an Incomplete job will be done and lets the dispatcher change it. */
export function FollowUpPanel({ job, onChanged }: Props) {
  const [date, setDate] = useState(job.follow_up_date ?? tomorrow());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function save(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const next = await setFollowUp(job.id, job.version, date);
      notifyJobsChanged();
      onChanged(next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not change the day.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="grid gap-3 rounded-xl border border-line p-4">
      <p className={ui.muted}>
        {job.follow_up_date
          ? `To be done on ${job.follow_up_date}.`
          : 'No day set: the technician said it can’t be done. You can still pick a day.'}
      </p>
      <label className={ui.label}>
        Day it will be done
        <input
          type="date"
          className={ui.input}
          min={today()}
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
      </label>
      {error && (
        <p role="alert" className={ui.error}>
          {error}
        </p>
      )}
      <button className={`${ui.btnSmall} justify-self-start`} disabled={busy || !date}>
        {busy ? 'Saving…' : 'Change day'}
      </button>
    </form>
  );
}
