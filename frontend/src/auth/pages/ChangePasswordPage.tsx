import { useState, type FormEvent } from 'react';
import { changePassword } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import { ui } from '../../shared/ui';

/** For anyone signed in. This session stays signed in; the person's other sessions end. */
export default function ChangePasswordPage() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErrors({});
    setDone(false);
    if (next !== again) {
      setErrors({ again: 'The two new passwords do not match.' });
      return;
    }
    setBusy(true);
    try {
      await changePassword(current, next);
      setDone(true);
      setCurrent('');
      setNext('');
      setAgain('');
    } catch (err) {
      setErrors(
        err instanceof ApiError
          ? { ...err.fieldErrors, _: err.message }
          : { _: 'Could not reach the server.' },
      );
    } finally {
      setBusy(false);
    }
  }

  const only = (k: string) => errors[k] && <span className={ui.error}>{errors[k]}</span>;

  return (
    <div className="mx-auto max-w-md">
      <h1 className={ui.h1}>Change password</h1>
      <form onSubmit={onSubmit} className={ui.form}>
        <label className={ui.label}>
          Current password
          <input
            className={ui.input}
            type="password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            required
            autoComplete="current-password"
          />
          {only('current_password')}
        </label>
        <label className={ui.label}>
          New password
          <input
            className={ui.input}
            type="password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            required
            autoComplete="new-password"
          />
          {only('new_password')}
        </label>
        <label className={ui.label}>
          Type the new password again
          <input
            className={ui.input}
            type="password"
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            required
            autoComplete="new-password"
          />
          {only('again')}
        </label>
        {errors._ && !errors.current_password && !errors.new_password && !errors.again && (
          <p role="alert" className={ui.error}>
            {errors._}
          </p>
        )}
        {done && <p role="status">Password changed. Your other sessions were signed out.</p>}
        <button className={ui.btn} disabled={busy}>
          {busy ? 'Saving…' : 'Change password'}
        </button>
      </form>
    </div>
  );
}
