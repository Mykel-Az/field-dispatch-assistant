// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/http';
import TeamMemberForm from './TeamMemberForm';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ createUser: vi.fn() }));
vi.mock('../../shared/api/client', () => api);

let root: Root;
let host: HTMLElement;
const onDone = vi.fn();
const onCancel = vi.fn();
beforeEach(() => {
  api.createUser.mockReset().mockResolvedValue({});
  onDone.mockReset();
  onCancel.mockReset();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const mount = () =>
  act(async () => root.render(<TeamMemberForm onDone={onDone} onCancel={onCancel} />));
const field = (label: string) =>
  [...host.querySelectorAll('label')]
    .find((l) => l.textContent?.startsWith(label))!
    .querySelector('input,select') as HTMLInputElement;
const type = (el: HTMLInputElement, value: string) =>
  act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  });
const submit = () =>
  act(async () => {
    host
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  });

describe('TeamMemberForm', () => {
  it('marks what is missing instead of sending', async () => {
    await mount();
    await submit();
    expect(api.createUser).not.toHaveBeenCalled();
    expect(host.querySelectorAll('[aria-invalid="true"]')).toHaveLength(3);
  });

  it('offers dispatcher and head dispatcher but not technician', async () => {
    await mount();
    const roles = [...field('Role').querySelectorAll('option')].map((o) => o.textContent);
    expect(roles).not.toContain('Technician');
    expect(roles.length).toBe(2);
  });

  it('creates the member and tells the page', async () => {
    await mount();
    await type(field('Full name'), 'Ada Lovelace');
    await type(field('Email'), 'ada@example.com');
    await type(field('Temporary password'), 'Str0ng-pass-word!');
    await submit();
    expect(api.createUser).toHaveBeenCalledWith({
      full_name: 'Ada Lovelace',
      email: 'ada@example.com',
      password: 'Str0ng-pass-word!',
      role: 'dispatcher',
    });
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it('shows the server’s reason next to the field and stays open', async () => {
    api.createUser.mockRejectedValue(new ApiError(400, { email: ['That email is already used.'] }));
    await mount();
    await type(field('Full name'), 'Ada');
    await type(field('Email'), 'ada@example.com');
    await type(field('Temporary password'), 'x');
    await submit();
    expect(host.textContent).toContain('That email is already used.');
    expect(host.querySelector('[aria-invalid="true"]')).toBeTruthy();
    expect(onDone).not.toHaveBeenCalled();
  });

  it('cancels', async () => {
    await mount();
    await act(async () =>
      (
        [...host.querySelectorAll('button')].find((b) => b.textContent === 'Cancel') as HTMLElement
      ).click(),
    );
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});
