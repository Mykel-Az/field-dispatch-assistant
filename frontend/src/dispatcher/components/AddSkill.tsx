import { useState } from 'react';
import { createSkill, type Skill } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import { ui } from '../../shared/ui';

/**
 * "Add a skill that isn't listed" (ADR-035). The skill is added to this organization and
 * handed to the form to select; the planner treats it like any other skill.
 */
export default function AddSkill({
  onAdded,
  disabled = false,
}: {
  onAdded: (skill: Skill) => void;
  disabled?: boolean;
}) {
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);

  async function add() {
    const wanted = name.trim();
    if (!wanted || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const skill = await createSkill(wanted);
      onAdded(skill);
      setName('');
      setMessage({ text: `“${skill.name}” is selected.`, error: false });
    } catch (e) {
      const detail = e instanceof ApiError ? (e.fieldErrors.name ?? e.message) : '';
      setMessage({ text: detail || 'Could not add the skill. Try again.', error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1">
      <label className="text-sm font-medium text-ink-muted" htmlFor="add-skill">
        Not listed? Add a skill
      </label>
      <div className="flex gap-2">
        <input
          id="add-skill"
          className={`${ui.input} min-w-0 flex-1`}
          value={name}
          maxLength={60}
          disabled={disabled}
          placeholder="e.g. Pool cleaning"
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault(); // Enter adds the skill; it does not submit the whole form
              void add();
            }
          }}
        />
        <button
          type="button"
          className={ui.btnOutline}
          disabled={disabled || busy || !name.trim()}
          onClick={() => void add()}
        >
          {busy ? 'Adding…' : 'Add'}
        </button>
      </div>
      <p
        role={message?.error ? 'alert' : 'status'}
        className={message?.error ? ui.error : ui.muted}
      >
        {message?.text}
      </p>
    </div>
  );
}
