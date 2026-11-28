// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import Dialog from './Dialog';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  document.body.style.overflow = '';
});

describe('Dialog', () => {
  it('is a named modal window holding its content, and locks the page behind it', async () => {
    await act(async () =>
      root.render(
        <Dialog title="Add a technician" onClose={() => undefined}>
          <input aria-label="Name" />
        </Dialog>,
      ),
    );
    const d = host.querySelector('[role=dialog]')!;
    expect(d.getAttribute('aria-modal')).toBe('true');
    expect(host.querySelector(`#${d.getAttribute('aria-labelledby')}`)?.textContent).toBe(
      'Add a technician',
    );
    expect(document.activeElement).toBe(host.querySelector('input'));
    expect(document.body.style.overflow).toBe('hidden');
  });

  it('closes on Escape, gives the page back and returns focus to the opener', async () => {
    const opener = document.createElement('button');
    document.body.append(opener);
    opener.focus();
    const onClose = vi.fn();
    await act(async () =>
      root.render(
        <Dialog title="T" onClose={onClose}>
          <input />
        </Dialog>,
      ),
    );
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    });
    expect(onClose).toHaveBeenCalledTimes(1);
    await act(async () => root.render(<div />));
    expect(document.body.style.overflow).toBe('');
    expect(document.activeElement).toBe(opener);
    opener.remove();
  });

  it('does not close on a click outside, so a half-filled form is not lost', async () => {
    const onClose = vi.fn();
    await act(async () =>
      root.render(
        <Dialog title="T" onClose={onClose}>
          <input />
        </Dialog>,
      ),
    );
    await act(async () => (host.firstElementChild as HTMLElement).click());
    expect(onClose).not.toHaveBeenCalled();
  });
});
