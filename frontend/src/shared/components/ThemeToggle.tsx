import { useState } from 'react';
import { currentTheme, setTheme, type Theme } from '../theme';

/** A switch between the light and dark theme. */
export default function ThemeToggle() {
  const [theme, setCurrent] = useState<Theme>(currentTheme);
  const dark = theme === 'dark';
  return (
    <button
      type="button"
      className="grid size-11 shrink-0 place-items-center rounded-xl border-[1.5px] border-line-strong bg-surface"
      aria-label="Dark mode"
      aria-pressed={dark}
      title={dark ? 'Switch to day' : 'Switch to night'}
      onClick={() => {
        const next: Theme = dark ? 'light' : 'dark';
        setTheme(next);
        setCurrent(next);
      }}
    >
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {dark ? (
          <>
            <circle cx="10" cy="10" r="3.5" />
            <path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.3 4.3l1.4 1.4M14.3 14.3l1.4 1.4M4.3 15.7l1.4-1.4M14.3 5.7l1.4-1.4" />
          </>
        ) : (
          <path d="M16.5 11.5A7 7 0 0 1 8.5 3.5a7 7 0 1 0 8 8z" />
        )}
      </svg>
    </button>
  );
}
