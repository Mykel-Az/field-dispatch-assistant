// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/http';
import type { User } from '../../shared/api/models';
import ResetPasswordDialog from './ResetPasswordDialog';
import { temporaryPassword } from './temporaryPassword';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ setUserPassword: vi.fn() }));
vi.mock('../../shared/api/client', () => api);

const target = { id: 7, full_name: 'Kofi Mensah', email: 'kofi@example.com' } as User;

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  api.setUserPassword.mockReset().mockResolvedValue(undefined);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const mount = () =>
  act(async () => root.render(<ResetPasswordDialog target={target} onClose={vi.fn()} />));
const box = () => host.querySelector<HTMLInputElement>('input')!;
const submit = () =>
  act(async () => {
    host
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  });

describe('temporaryPassword', () => {
  it('is 12 characters, avoids look-alikes, and has a digit', () => {
    for (let i = 0; i < 50; i++) {
      const p = temporaryPassword();
      expect(p).toHaveLength(12);
      expect(p).toMatch(/\d/);
      expect(p).not.toMatch(/[0O1lI]/);
    }
    expect(temporaryPassword()).not.toBe(temporaryPassword());
  });
});

describe('ResetPasswordDialog', () => {
  it('sets the suggested password and shows it once', async () => {
    await mount();
    const suggested = box().value;
    expect(suggested).toHaveLength(12);
    await submit();
    expect(api.setUserPassword).toHaveBeenCalledWith(7, suggested);
    expect(host.textContent).toContain(suggested);
    expect(host.textContent).toContain('not shown again');
    expect(host.querySelector('form')).toBeNull();
  });

  it('sends a password the head typed instead', async () => {
    await mount();
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(
        box(),
        'My-own-Passw0rd',
      );
      box().dispatchEvent(new Event('input', { bubbles: true }));
    });
    await submit();
    expect(api.setUserPassword).toHaveBeenCalledWith(7, 'My-own-Passw0rd');
  });

  it('shows the server’s reason for a weak password and keeps the form', async () => {
    api.setUserPassword.mockRejectedValue(
      new ApiError(400, { new_password: ['This password is too common.'] }),
    );
    await mount();
    await submit();
    expect(host.textContent).toContain('too common');
    expect(host.querySelector('form')).not.toBeNull();
  });
});
