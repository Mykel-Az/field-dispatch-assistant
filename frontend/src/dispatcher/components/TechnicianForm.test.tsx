// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Technician } from '../../shared/api/models';
import TechnicianForm from './TechnicianForm';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({
  createUser: vi.fn(),
  updateTechnician: vi.fn(),
  fetchSkills: vi.fn(),
  createSkill: vi.fn(),
}));
vi.mock('../../shared/api/client', () => api);

const plumbers = { id: 1, name: 'Plumbers', description: null, is_custom: false };
const pool = { id: 9, name: 'Pool cleaning', description: null, is_custom: true };
const technician = {
  id: 5,
  user: { id: 2, email: 't@example.com', full_name: 'Tess Tech' },
  skills: [plumbers],
  shift_start: '08:00:00',
  shift_end: '17:00:00',
  phone: null,
} as unknown as Technician;

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  api.updateTechnician.mockReset().mockResolvedValue({});
  api.fetchSkills.mockReset().mockResolvedValue([plumbers]);
  api.createSkill.mockReset().mockResolvedValue(pool);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const chips = () =>
  [...host.querySelectorAll('[aria-label="Chosen skills"] li')].map((li) => li.firstChild?.textContent);

describe('TechnicianForm custom skills', () => {
  it('adds a skill that is not listed, selects it, and saves it with the technician', async () => {
    await act(async () =>
      root.render(<TechnicianForm technician={technician} onDone={() => undefined} onCancel={() => undefined} />),
    );
    const field = host.querySelector('[role=combobox]') as HTMLInputElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(field, 'Pool cleaning');
      field.dispatchEvent(new Event('input', { bubbles: true }));
    });
    await act(async () =>
      (
        [...host.querySelectorAll('[role=option]')].find((o) =>
          o.textContent?.startsWith('Add “Pool cleaning”'),
        ) as HTMLElement
      ).click(),
    );
    expect(chips()).toEqual(['Plumbers', 'Pool cleaning']); // what they already had stays
    await act(async () => {
      host.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    expect(api.updateTechnician).toHaveBeenCalledWith(
      5,
      expect.objectContaining({ skill_ids: [1, 9] }),
    );
  });
});

describe('TechnicianForm tells you what is missing', () => {
  const submit = () =>
    act(async () => {
      host
        .querySelector('form')!
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });

  it('marks the empty name, email, password and skills instead of doing nothing', async () => {
    await act(async () =>
      root.render(<TechnicianForm onDone={() => undefined} onCancel={() => undefined} />),
    );
    await submit();
    expect(api.createUser).not.toHaveBeenCalled();
    expect(host.querySelectorAll('[aria-invalid="true"]')).toHaveLength(4);
    expect(host.textContent).toContain('Enter the full name.');
    expect(host.textContent).toContain('Enter an email address.');
    expect(host.textContent).toContain('Choose a temporary password.');
    expect(host.textContent).toContain('Choose at least one skill.');
  });

  it('saves an existing technician with no new account fields to fill in', async () => {
    await act(async () =>
      root.render(
        <TechnicianForm technician={technician} onDone={() => undefined} onCancel={() => undefined} />,
      ),
    );
    await submit();
    expect(host.querySelectorAll('[aria-invalid="true"]')).toHaveLength(0);
    expect(api.updateTechnician).toHaveBeenCalledTimes(1);
  });
});
