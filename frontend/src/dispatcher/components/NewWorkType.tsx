import { useState } from 'react';
import { createSkill, type Skill } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import { ui } from '../../shared/ui';

/**
 * "Something else": name a kind of work that is not on the list (ADR-037). It is saved as a
 * skill of this organization, so it is picked here next time and offered on the technician
 * form too; the planner only gives such a job to a technician who has the skill.
 */
export default function NewWorkType({ onAdded }: { onAdded: (skill: Skill) => void }) {
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function add() {
    const wanted = name.trim();
    if (!wanted || busy) return;
    setBusy(true);
    setError('');
    try {
      onAdded(await createSkill(wanted));
      setName('');
    } catch (e) {
      const detail = e instanceof ApiError ? (e.fieldErrors.name ?? e.message) : '';
      setError(detail || 'Could not add this kind of work. Try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1">
      <label className="text-sm font-medium text-ink-muted" htmlFor="new-work-type">
        What kind of work is it?
      </label>
      <div className="flex gap-2">
        <input
          id="new-work-type"
          className={`${ui.input} min-w-0 flex-1`}
          value={name}
          maxLength={60}
          placeholder="e.g. Solar panel install"
          autoComplete="off"
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault(); // Enter adds it; it does not submit the job
              void add();
            }
          }}
        />
        <button
          type="button"
          className={ui.btnOutline}
          disabled={busy || !name.trim()}
          onClick={() => void add()}
        >
          {busy ? 'Adding…' : 'Add'}
        </button>
      </div>
      {error && (
        <p role="alert" className={ui.error}>
          {error}
        </p>
      )}
    </div>
  );
}
