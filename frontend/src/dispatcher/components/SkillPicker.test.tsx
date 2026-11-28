// @vitest-environment jsdom
import { act, useState } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/http';
import type { Skill } from '../../shared/api/client';
import SkillPicker from './SkillPicker';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ createSkill: vi.fn() }));
vi.mock('../../shared/api/client', () => api);

const sk = (id: number, name: string, is_custom = false): Skill => ({
  id,
  name,
  description: null,
  is_custom,
});
const PRESETS = [sk(1, 'Electricians'), sk(2, 'Plumbers'), sk(3, 'Painters')];
const pool = sk(9, 'Pool cleaning', true);

let root: Root;
let host: HTMLElement;
const onAdded = vi.fn();
const seen = vi.fn();

function Harness({ disabled = false, start = [] as number[] }) {
  const [skills, setSkills] = useState(PRESETS);
  const [ids, setIds] = useState(start);
  seen(ids);
  return (
    <SkillPicker
      skills={skills}
      selectedIds={ids}
      disabled={disabled}
      onChange={setIds}
      onAdded={(s) => {
        onAdded(s);
        setSkills((l) => [...l, s]);
      }}
    />
  );
}

beforeEach(() => {
  api.createSkill.mockReset().mockResolvedValue(pool);
  onAdded.mockReset();
  seen.mockReset();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const mount = (props = {}) => act(async () => root.render(<Harness {...props} />));
const input = () => host.querySelector('[role=combobox]') as HTMLInputElement;
const options = () => [...host.querySelectorAll('[role=option]')].map((o) => o.textContent);
const chips = () =>
  [...host.querySelectorAll('[aria-label="Chosen skills"] li')].map(
    (li) => li.firstChild?.textContent,
  );
const type = (value: string) =>
  act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input(), value);
    input().dispatchEvent(new Event('input', { bubbles: true }));
  });
const key = async (k: string) => {
  const e = new KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true });
  await act(async () => {
    input().dispatchEvent(e);
  });
  return e;
};
const click = (el: Element) => act(async () => (el as HTMLElement).click());
const option = (text: string) =>
  [...host.querySelectorAll('[role=option]')].find((o) => o.textContent === text)!;

describe('SkillPicker', () => {
  it('lists nothing until the box is used, then every skill', async () => {
    await mount();
    expect(options()).toEqual([]);
    await click(input());
    expect(options()).toEqual(['Electricians', 'Plumbers', 'Painters']);
  });

  it('filters as you type, ignoring case', async () => {
    await mount();
    await type('pa');
    expect(options()).toEqual(['Painters', 'Add “pa” as a new skill']);
  });

  it('chooses a skill by clicking it, shows it as a chip and takes it off the list', async () => {
    await mount();
    await click(input());
    await click(option('Plumbers'));
    expect(chips()).toEqual(['Plumbers']);
    expect(options()).toEqual([]); // the list closes so it never covers the buttons below
    await click(input());
    expect(options()).toEqual(['Electricians', 'Painters']);
  });

  it('removes a chip', async () => {
    await mount({ start: [2] });
    await click(host.querySelector('[aria-label="Remove Plumbers"]')!);
    expect(chips()).toEqual([]);
  });

  it('chooses with the arrow keys and Enter, and Enter never submits the form', async () => {
    const submitted = vi.fn((e: Event) => e.preventDefault());
    host.addEventListener('submit', submitted);
    await mount();
    await click(input());
    await key('ArrowDown');
    const enter = await key('Enter');
    expect(enter.defaultPrevented).toBe(true);
    expect(chips()).toEqual(['Plumbers']);
    expect(submitted).not.toHaveBeenCalled();
  });

  it('offers to add what is not there, creates it, selects it and says so', async () => {
    await mount();
    await type('Pool cleaning');
    expect(options()).toEqual(['Add “Pool cleaning” as a new skill']);
    await click(option('Add “Pool cleaning” as a new skill'));
    expect(api.createSkill).toHaveBeenCalledWith('Pool cleaning');
    expect(onAdded).toHaveBeenCalledWith(pool);
    expect(chips()).toEqual(['Pool cleaning']);
    expect(input().value).toBe('');
    expect(host.querySelector('[role=status]')?.textContent).toContain(
      '“Pool cleaning” is selected.',
    );
  });

  it('adds with Enter when the new-skill line is the one highlighted', async () => {
    await mount();
    await type('Pool cleaning');
    await key('Enter');
    expect(api.createSkill).toHaveBeenCalledTimes(1);
    expect(chips()).toEqual(['Pool cleaning']);
  });

  it('does not offer to add a name that already exists, in any case', async () => {
    await mount();
    await type('plumbers');
    expect(options()).toEqual(['Plumbers']);
  });

  it('says "already selected" for a name that is a chip already', async () => {
    await mount({ start: [2] });
    await type('plumbers');
    expect(options()).toEqual([]);
    expect(host.textContent).toContain('Already selected.');
  });

  it('shows the server’s reason when the name is refused, and keeps what was typed', async () => {
    api.createSkill.mockRejectedValue(new ApiError(400, { name: ['Use 2 to 60 characters.'] }));
    await mount();
    await type('x');
    await click(option('Add “x” as a new skill'));
    expect(host.querySelector('[role=alert]')?.textContent).toContain('Use 2 to 60 characters.');
    expect(input().value).toBe('x');
    expect(chips()).toEqual([]);
  });

  it('says so when it cannot reach the server', async () => {
    api.createSkill.mockRejectedValue(new Error('offline'));
    await mount();
    await type('Pool cleaning');
    await click(option('Add “Pool cleaning” as a new skill'));
    expect(host.querySelector('[role=alert]')?.textContent).toContain('Could not add the skill');
  });

  it('Escape closes the list and is kept from closing a window around it', async () => {
    await mount();
    await click(input());
    const esc = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true });
    const outside = vi.fn();
    document.addEventListener('keydown', outside);
    await act(async () => {
      input().dispatchEvent(esc);
    });
    document.removeEventListener('keydown', outside);
    expect(options()).toEqual([]);
    expect(outside).not.toHaveBeenCalled();
  });

  it('is off when the form is locked', async () => {
    await mount({ disabled: true, start: [1] });
    expect(input().disabled).toBe(true);
    expect(
      (host.querySelector('[aria-label="Remove Electricians"]') as HTMLButtonElement).disabled,
    ).toBe(true);
  });
});
