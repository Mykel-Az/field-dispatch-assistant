// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import UsersPage from './UsersPage';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({
  fetchUsers: vi.fn(),
  deactivateUser: vi.fn(),
  reactivateUser: vi.fn(),
  setUserPassword: vi.fn(),
  createUser: vi.fn(),
  fetchTechnicians: vi.fn(),
  fetchSkills: vi.fn(),
}));
vi.mock('../../shared/api/client', () => api);
vi.mock('../../auth/useAuth', () => ({ useAuth: () => ({ user: { id: 1 } }) }));

const row = (id: number, name: string, is_active = true) => ({
  id,
  full_name: name,
  email: `${name.toLowerCase()}@example.com`,
  role: 'dispatcher',
  is_active,
});

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  api.fetchUsers.mockReset().mockResolvedValue({
    count: 3,
    results: [row(1, 'Me'), row(2, 'Lena'), row(3, 'Ravi', false)],
  });
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

describe('UsersPage reset password', () => {
  it('offers Reset password for other active people only, and opens the dialog', async () => {
    await act(async () => root.render(<UsersPage />));
    const buttons = [...host.querySelectorAll('button')].filter(
      (b) => b.textContent === 'Reset password',
    );
    expect(buttons).toHaveLength(1); // not me (id 1), not the deactivated one
    await act(async () => buttons[0].click());
    expect(document.body.textContent).toContain('Reset password for Lena');
  });
});
