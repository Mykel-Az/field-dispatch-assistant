import { useState, type FormEvent } from 'react';
import { setUserPassword } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import type { User } from '../../shared/api/models';
import Dialog from '../../shared/components/Dialog';
import { ui } from '../../shared/ui';
import { temporaryPassword } from './temporaryPassword';

interface Props {
  target: User;
  onClose: () => void;
}

/** The head dispatcher sets a new password for a team member and passes it on. */
export default function ResetPasswordDialog({ target, onClose }: Props) {
  const [password, setPassword] = useState(temporaryPassword);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [doneWith, setDoneWith] = useState('');
  const [copied, setCopied] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await setUserPassword(target.id, password);
      setDoneWith(password);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (err.fieldErrors.new_password ?? err.message)
          : 'Could not reach the server.',
      );
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(doneWith);
      setCopied(true);
    } catch {
      setCopied(false); // the password is on screen; it can be copied by hand
    }
  }

  return (
    <Dialog title={`Reset password for ${target.full_name || target.email}`} onClose={onClose}>
      {doneWith ? (
        <div className={ui.form}>
          <p role="status">
            The password is changed and {target.full_name || target.email} is signed out everywhere.
            Give them this temporary password and ask them to change it after signing in (account
            menu, Change password). It is not shown again.
          </p>
          <p className="rounded-xl border border-line-strong bg-canvas p-3 text-center font-mono text-lg select-all">
            {doneWith}
          </p>
          <div className={ui.row}>
            <button type="button" className={ui.btnSmall} onClick={() => void copy()}>
              {copied ? 'Copied' : 'Copy'}
            </button>
            <button type="button" className={ui.btn} onClick={onClose}>
              Done
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={onSubmit} className={ui.form}>
          <p className={ui.muted}>
            A temporary password is suggested. You can type your own. {target.email} will be signed
            out everywhere.
          </p>
          <label className={ui.label}>
            New password
            <input
              className={`${ui.input} font-mono`}
              type="text"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="off"
            />
          </label>
          {error && (
            <p role="alert" className={ui.error}>
              {error}
            </p>
          )}
          <div className={ui.row}>
            <button className={ui.btn} disabled={busy || !password}>
              {busy ? 'Saving…' : 'Set password'}
            </button>
            <button type="button" className={ui.btnSmall} onClick={onClose}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
