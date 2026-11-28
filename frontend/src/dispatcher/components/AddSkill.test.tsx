// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/http';
import AddSkill from './AddSkill';
import { withSkill } from './withSkill';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ createSkill: vi.fn() }));
vi.mock('../../shared/api/client', () => api);

const pool = { id: 7, name: 'Pool cleaning', description: null, is_custom: true };

let root: Root;
let host: HTMLElement;
const onAdded = vi.fn();
beforeEach(() => {
  api.createSkill.mockReset().mockResolvedValue(pool);
  onAdded.mockReset();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});
const mount = (props: { disabled?: boolean } = {}) =>
  act(async () => root.render(<AddSkill onAdded={onAdded} {...props} />));
const input = () => host.querySelector('input') as HTMLInputElement;
const button = () => host.querySelector('button') as HTMLButtonElement;
const type = (value: string) =>
  act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input(), value);
    input().dispatchEvent(new Event('input', { bubbles: true }));
  });

describe('withSkill', () => {
  const a = { id: 1, name: 'Plumbers', description: null, is_custom: false };
  it('adds a new skill in name order, and never twice', () => {
    expect(withSkill([a], pool).map((s) => s.name)).toEqual(['Plumbers', 'Pool cleaning']);
    expect(withSkill([a, pool], pool)).toHaveLength(2);
    expect(withSkill([pool], a).map((s) => s.name)).toEqual(['Plumbers', 'Pool cleaning']);
  });
});

describe('AddSkill', () => {
  it('adds the skill, hands it over, clears the box and says it is selected', async () => {
    await mount();
    await type('  Pool cleaning ');
    await act(async () => button().click());
    expect(api.createSkill).toHaveBeenCalledWith('Pool cleaning');
    expect(onAdded).toHaveBeenCalledWith(pool);
    expect(input().value).toBe('');
    expect(host.textContent).toContain('“Pool cleaning” is selected.');
  });

  it('cannot add an empty name', async () => {
    await mount();
    expect(button().disabled).toBe(true);
    await type('   ');
    expect(button().disabled).toBe(true);
    expect(api.createSkill).not.toHaveBeenCalled();
  });

  it('Enter adds the skill and does not submit the surrounding form', async () => {
    const submitted = vi.fn((e: Event) => e.preventDefault());
    host.addEventListener('submit', submitted);
    await mount();
    await type('Pool cleaning');
    const event = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true });
    await act(async () => input().dispatchEvent(event));
    expect(event.defaultPrevented).toBe(true);
    expect(api.createSkill).toHaveBeenCalledTimes(1);
    expect(submitted).not.toHaveBeenCalled();
  });

  it('shows the server’s reason when the name is refused, and keeps what was typed', async () => {
    api.createSkill.mockRejectedValue(
      new ApiError(400, { name: ['Use 2 to 60 characters.'] }),
    );
    await mount();
    await type('x');
    await act(async () => button().click());
    expect(host.querySelector('[role=alert]')?.textContent).toContain('Use 2 to 60 characters.');
    expect(input().value).toBe('x');
    expect(onAdded).not.toHaveBeenCalled();
  });

  it('says so when it cannot reach the server', async () => {
    api.createSkill.mockRejectedValue(new Error('offline'));
    await mount();
    await type('Pool cleaning');
    await act(async () => button().click());
    expect(host.querySelector('[role=alert]')?.textContent).toContain('Could not add the skill');
  });

  it('is off when the form is locked', async () => {
    await mount({ disabled: true });
    expect(input().disabled).toBe(true);
    expect(button().disabled).toBe(true);
  });
});
