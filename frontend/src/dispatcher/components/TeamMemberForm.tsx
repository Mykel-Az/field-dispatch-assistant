import { useRef, useState, type FormEvent } from 'react';
import { createUser } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import { ROLE_LABEL, type CreateUserInput, type Role } from '../../shared/api/models';
import { focusFirstInvalid, newAccountProblems } from '../../shared/formErrors';
import { ui } from '../../shared/ui';

/** Adds a dispatcher or head dispatcher (technicians have their own form). */
export default function TeamMemberForm({
  onDone,
  onCancel,
}: {
  onDone: () => void;
  onCancel: () => void;
}) {
  const [form, setForm] = useState({
    email: '',
    password: '',
    full_name: '',
    role: 'dispatcher' as Role,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const problems = newAccountProblems(form);
    if (Object.keys(problems).length > 0) {
      setErrors(problems);
      setTimeout(() => focusFirstInvalid(formRef.current), 0);
      return;
    }
    setBusy(true);
    setErrors({});
    const input: CreateUserInput = { ...form };
    try {
      await createUser(input);
      onDone();
    } catch (err) {
      const fields = err instanceof ApiError ? err.fieldErrors : {};
      setErrors(
        err instanceof ApiError
          ? { ...fields, _: err.message }
          : { _: 'Could not reach the server.' },
      );
      setTimeout(() => focusFirstInvalid(formRef.current), 0);
    } finally {
      setBusy(false);
    }
  }

  const err = (k: string) => errors[k] && <span className={ui.error}>{errors[k]}</span>;
  const bad = (k: string) => (errors[k] ? true : undefined);

  return (
    <form ref={formRef} onSubmit={onSubmit} className={ui.form} noValidate>
      <label className={ui.label}>
        Full name
        <input
          className={ui.input}
          value={form.full_name}
          aria-invalid={bad('full_name')}
          onChange={(e) => setForm({ ...form, full_name: e.target.value })}
        />
        {err('full_name')}
      </label>
      <label className={ui.label}>
        Email
        <input
          className={ui.input}
          type="email"
          value={form.email}
          aria-invalid={bad('email')}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
        />
        {err('email')}
      </label>
      <label className={ui.label}>
        Temporary password
        <input
          className={ui.input}
          type="password"
          value={form.password}
          aria-invalid={bad('password')}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          autoComplete="new-password"
        />
        {err('password')}
      </label>
      <label className={ui.label}>
        Role
        <select
          className={ui.input}
          value={form.role}
          onChange={(e) => setForm({ ...form, role: e.target.value as Role })}
        >
          {(Object.keys(ROLE_LABEL) as Role[])
            .filter((r) => r !== 'technician')
            .map((r) => (
              <option key={r} value={r}>
                {ROLE_LABEL[r]}
              </option>
            ))}
        </select>
        {err('role')}
      </label>

      {errors._ && !Object.keys(errors).some((k) => k !== '_') && (
        <p role="alert" className={ui.error}>
          {errors._}
        </p>
      )}
      <div className="flex gap-2">
        <button className={ui.btn} disabled={busy}>
          {busy ? 'Adding…' : 'Add member'}
        </button>
        <button type="button" className={ui.btnSmall} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
