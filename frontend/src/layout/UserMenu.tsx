import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ui } from '../shared/ui';

interface Props {
  name: string;
  role: string;
  org: string;
  settingsTo: string | null;
  onSignOut: () => void;
}

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join('') || '?';

/** Top-right account menu: who you are, settings, the theme switch and sign out. */
export default function UserMenu({ name, role, org, settingsTo, onSignOut }: Props) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open]);

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        className="flex h-11 items-center gap-2 rounded-xl border-[1.5px] border-line-strong bg-surface px-2"
        aria-label="Account menu"
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen(!open)}
      >
        <span
          aria-hidden="true"
          className="grid size-8 place-items-center rounded-full bg-brand-soft text-sm font-bold text-brand-ink"
        >
          {initials(name)}
        </span>
        <span className="hidden max-w-32 truncate text-sm font-semibold sm:inline">{name}</span>
        <svg
          width="12"
          height="12"
          viewBox="0 0 12 12"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <path d="M2 4.5l4 3.5 4-3.5" />
        </svg>
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-40 mt-2 grid w-64 gap-2 rounded-card border border-line bg-surface p-3 shadow-xl"
        >
          <div className="border-b border-line pb-2">
            <div className="font-bold">{name}</div>
            <div className={ui.muted}>{role}</div>
            <div className={ui.muted}>{org}</div>
          </div>
          {settingsTo && (
            <Link
              role="menuitem"
              to={settingsTo}
              className={`${ui.btnSmall} text-center`}
              onClick={() => setOpen(false)}
            >
              Settings
            </Link>
          )}
          <Link
            role="menuitem"
            to="/account/password"
            className={`${ui.btnSmall} text-center`}
            onClick={() => setOpen(false)}
          >
            Change password
          </Link>
          <button type="button" role="menuitem" className={ui.btnSmall} onClick={onSignOut}>
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
