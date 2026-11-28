import { useEffect, useRef, useState, type FormEvent } from 'react';
import { createUser, fetchSkills, updateTechnician, type Skill } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import type { Technician } from '../../shared/api/models';
import { focusFirstInvalid, newAccountProblems } from '../../shared/formErrors';
import { ui } from '../../shared/ui';
import SkillPicker from './SkillPicker';
import { withSkill } from './withSkill';

const hhmm = (t: string) => t.slice(0, 5);

interface Props {
  /** Present = edit this technician; absent = create a new one. */
  technician?: Technician;
  onDone: () => void;
  onCancel: () => void;
}

export default function TechnicianForm({ technician, onDone, onCancel }: Props) {
  const editing = technician !== undefined;
  const [skills, setSkills] = useState<Skill[]>([]);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [phone, setPhone] = useState(technician?.phone ?? '');
  const [shiftStart, setShiftStart] = useState(technician ? hhmm(technician.shift_start) : '08:00');
  const [shiftEnd, setShiftEnd] = useState(technician ? hhmm(technician.shift_end) : '17:00');
  const [skillIds, setSkillIds] = useState<number[]>(technician?.skills.map((s) => s.id) ?? []);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    fetchSkills().then(setSkills).catch(() => setSkills([]));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const problems = {
      ...(editing ? {} : newAccountProblems({ full_name: fullName, email, password })),
      ...(shiftStart ? {} : { shift_start: 'Set when the shift starts.' }),
      ...(shiftEnd ? {} : { shift_end: 'Set when the shift ends.' }),
      ...(skillIds.length === 0 ? { skill_ids: 'Choose at least one skill.' } : {}),
    };
    if (Object.keys(problems).length > 0) {
      setErrors(problems);
      setTimeout(() => focusFirstInvalid(formRef.current), 0);
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      if (technician) {
        await updateTechnician(technician.id, {
          shift_start: shiftStart,
          shift_end: shiftEnd,
          phone: phone.trim() === '' ? null : phone.trim(),
          skill_ids: skillIds,
        });
      } else {
        // TIME: creating goes through POST /users/ (which has no phone field);
        // phone is added afterwards with Edit. Full-fidelity: accept phone there.
        await createUser({
          email,
          password,
          full_name: fullName,
          role: 'technician',
          technician: { shift_start: shiftStart, shift_end: shiftEnd, skill_ids: skillIds },
        });
      }
      onDone();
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

  const fieldError = (k: string) => errors[k] && <span className={ui.error}>{errors[k]}</span>;
  // Show the summary line only when no field-level message already explains it.
  const showSummary = errors._ && !Object.keys(errors).some((k) => k !== '_');

  return (
    <form ref={formRef} onSubmit={onSubmit} className={ui.form} noValidate>
      {!editing && (
        <>
          <label className={ui.label}>
            Full name
            <input className={ui.input} value={fullName} aria-invalid={errors.full_name ? true : undefined} onChange={(e) => setFullName(e.target.value)} />
            {fieldError('full_name')}
          </label>
          <label className={ui.label}>
            Email
            <input className={ui.input} type="email" value={email} aria-invalid={errors.email ? true : undefined} onChange={(e) => setEmail(e.target.value)} />
            {fieldError('email')}
          </label>
          <label className={ui.label}>
            Temporary password
            <input className={ui.input} type="password" value={password} aria-invalid={errors.password ? true : undefined} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
            {fieldError('password')}
          </label>
        </>
      )}

      <div className={ui.row}>
        <label className={ui.label}>
          Shift starts
          <input className={ui.input} type="time" value={shiftStart} aria-invalid={errors.shift_start ? true : undefined} onChange={(e) => setShiftStart(e.target.value)} />
          {fieldError('shift_start')}
        </label>
        <label className={ui.label}>
          Shift ends
          <input className={ui.input} type="time" value={shiftEnd} aria-invalid={errors.shift_end ? true : undefined} onChange={(e) => setShiftEnd(e.target.value)} />
          {fieldError('shift_end')}
        </label>
      </div>

      {editing && (
        <label className={ui.label}>
          Phone
           <input
            className={ui.input}
            type="tel"
            inputMode="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            maxLength={20}
            pattern="\+?[0-9\s().\-]{7,20}"
            title="Digits, spaces, + ( ) - . only, e.g. +1 (555) 123-4567"
           />
          {fieldError('phone')}
        </label>
      )}

      <SkillPicker
        skills={skills}
        selectedIds={skillIds}
        invalid={Boolean(errors.skill_ids)}
        onChange={setSkillIds}
        onAdded={(skill) => setSkills((list) => withSkill(list, skill))}
      />
      {fieldError('skill_ids')}

      {showSummary && <p role="alert" className={ui.error}>{errors._}</p>}
      {errors.non_field_errors && <p role="alert" className={ui.error}>{errors.non_field_errors}</p>}

      <div className="flex gap-2">
        <button className={ui.btn} disabled={busy}>{busy ? 'Saving…' : editing ? 'Save changes' : 'Add technician'}</button>
        <button type="button" className={ui.btnSmall} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}