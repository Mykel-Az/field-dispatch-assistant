// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/http';
import ChangePasswordPage from './ChangePasswordPage';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({
  changePassword: vi.fn(),
}));
vi.mock('../../shared/api/client', () => api);

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  api.changePassword.mockReset().mockResolvedValue(undefined);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const show = (ui: React.ReactElement, url = '/') =>
  act(async () => root.render(<MemoryRouter initialEntries={[url]}>{ui}</MemoryRouter>));
const input = (label: string) => {
  const l = [...host.querySelectorAll('label')].find((x) => x.textContent?.trim().startsWith(label));
  expect(l, label).toBeTruthy();
  return l!.querySelector('input') as HTMLInputElement;
};
const type = (el: HTMLInputElement, value: string) =>
  act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  });
const submit = () =>
  act(async () => {
    host.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  });

describe('ChangePasswordPage', () => {
  it('changes the password and clears the boxes', async () => {
    await show(<ChangePasswordPage />);
    await type(input('Current password'), 'old-Passw0rd!x');
    await type(input('New password'), 'New-Passw0rd!x');
    await type(input('Type the new password again'), 'New-Passw0rd!x');
    await submit();
    expect(api.changePassword).toHaveBeenCalledWith('old-Passw0rd!x', 'New-Passw0rd!x');
    expect(host.textContent).toContain('Password changed');
    expect(input('Current password').value).toBe('');
  });

  it('shows "Current password is incorrect" on the right field', async () => {
    api.changePassword.mockRejectedValue(
      new ApiError(400, { current_password: ['Current password is incorrect.'] }),
    );
    await show(<ChangePasswordPage />);
    await type(input('Current password'), 'wrong');
    await type(input('New password'), 'New-Passw0rd!x');
    await type(input('Type the new password again'), 'New-Passw0rd!x');
    await submit();
    expect(host.textContent).toContain('Current password is incorrect.');
    expect(host.textContent).not.toContain('Password changed');
  });

  it('does not send two new passwords that differ', async () => {
    await show(<ChangePasswordPage />);
    await type(input('Current password'), 'old');
    await type(input('New password'), 'a-Passw0rd!x1');
    await type(input('Type the new password again'), 'b-Passw0rd!x2');
    await submit();
    expect(api.changePassword).not.toHaveBeenCalled();
    expect(host.textContent).toContain('do not match');
  });
});
