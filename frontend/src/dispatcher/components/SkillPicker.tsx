import { useEffect, useId, useRef, useState } from 'react';
import { createSkill, type Skill } from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import { ui } from '../../shared/ui';

interface Props {
  skills: Skill[];
  selectedIds: number[];
  onChange: (ids: number[]) => void;
  /** A skill that did not exist was just created; add it to the list the form keeps. */
  onAdded: (skill: Skill) => void;
  disabled?: boolean;
  /** Mark the box red: the form was sent without a skill. */
  invalid?: boolean;
}

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

/**
 * Pick skills from a list you can search; if what you type is not there, add it as a new
 * skill (ADR-035). Chosen skills show as chips you can remove. Enter chooses the highlighted
 * line and never submits the form around it.
 */
export default function SkillPicker({
  skills,
  selectedIds,
  onChange,
  onAdded,
  disabled = false,
  invalid = false,
}: Props) {
  const id = useId();
  const listId = `${id}-list`;
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);

  const listRef = useRef<HTMLUListElement>(null);
  // The list floats over what is below; scroll the window so all of it can be seen.
  useEffect(() => {
    if (open) listRef.current?.scrollIntoView?.({ block: 'nearest' });
  }, [open, query]);

  const wanted = query.trim();
  const chosen = skills.filter((s) => selectedIds.includes(s.id));
  const matches = skills.filter(
    (s) => !selectedIds.includes(s.id) && s.name.toLowerCase().includes(wanted.toLowerCase()),
  );
  const exists = skills.some((s) => same(s.name, wanted));
  const canAdd = wanted.length > 0 && !exists;
  type Option = { key: string; label: string; run: () => void };
  const options: Option[] = matches.map((s) => ({
    key: `s${s.id}`,
    label: s.name,
    run: () => choose(s),
  }));
  if (canAdd) {
    options.push({ key: 'new', label: `Add “${wanted}” as a new skill`, run: () => void add() });
  }
  const current = Math.min(active, Math.max(options.length - 1, 0));

  function choose(skill: Skill) {
    onChange([...selectedIds, skill.id]);
    setQuery('');
    setActive(0);
    setOpen(false); // the list floats over what is below it; close it once a skill is chosen
    setMessage(null);
  }

  async function add() {
    if (!wanted || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const skill = await createSkill(wanted);
      onAdded(skill);
      if (!selectedIds.includes(skill.id)) onChange([...selectedIds, skill.id]);
      setQuery('');
      setActive(0);
      setOpen(false);
      setMessage({ text: `“${skill.name}” is selected.`, error: false });
    } catch (e) {
      const detail = e instanceof ApiError ? (e.fieldErrors.name ?? e.message) : '';
      setMessage({ text: detail || 'Could not add the skill. Try again.', error: true });
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      setOpen(true);
      const step = e.key === 'ArrowDown' ? 1 : -1;
      setActive((options.length + current + step) % Math.max(options.length, 1));
    } else if (e.key === 'Enter') {
      e.preventDefault(); // choosing a skill must not submit the whole form
      if (open && options[current]) options[current].run();
    } else if (e.key === 'Escape' && open) {
      e.stopPropagation(); // close the list, not the window around the form
      setOpen(false);
    }
  }

  return (
    <div className="grid gap-2">
      <label className="text-sm font-medium text-ink-muted" htmlFor={`${id}-input`}>
        Skills
      </label>
      {chosen.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Chosen skills">
          {chosen.map((s) => (
            <li key={s.id} className={`${ui.chip} flex items-center gap-1`}>
              {s.name}
              <button
                type="button"
                className="grid size-6 place-items-center rounded-full hover:bg-surface"
                aria-label={`Remove ${s.name}`}
                disabled={disabled}
                onClick={() => onChange(selectedIds.filter((x) => x !== s.id))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="relative">
        <input
          id={`${id}-input`}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-invalid={invalid ? true : undefined}
          aria-activedescendant={
            open && options[current] ? `${id}-${options[current].key}` : undefined
          }
          className={ui.input}
          value={query}
          maxLength={60}
          disabled={disabled}
          placeholder="Search skills, or type a new one"
          autoComplete="off"
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
        />
        {open && !disabled && (
          <ul
            id={listId}
            ref={listRef}
            role="listbox"
            aria-label="Skills"
            className="absolute inset-x-0 top-full z-10 mt-1 max-h-56 overflow-y-auto rounded-xl border border-line bg-surface py-1 shadow-lg"
            onMouseDown={(e) => e.preventDefault()} // keep the input focused while clicking
          >
            {options.length === 0 && (
              <li className="px-3 py-2 text-sm text-ink-muted">
                {wanted ? 'Already selected.' : 'Every skill is selected.'}
              </li>
            )}
            {options.map((o, i) => (
              <li
                key={o.key}
                id={`${id}-${o.key}`}
                role="option"
                aria-selected={i === current}
                className={`cursor-pointer px-3 py-2 text-sm ${
                  i === current ? 'bg-brand-soft text-brand-ink' : ''
                } ${o.key === 'new' ? 'font-semibold' : ''}`}
                onMouseEnter={() => setActive(i)}
                onClick={o.run}
              >
                {o.label}
              </li>
            ))}
          </ul>
        )}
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
