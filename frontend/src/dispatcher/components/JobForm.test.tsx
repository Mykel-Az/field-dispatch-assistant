// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { JobDetail } from '../../shared/api/models';
import { ApiError } from '../../shared/api/http';
import JobForm from './JobForm';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({
  createJob: vi.fn(),
  fetchAiStatus: vi.fn(),
  suggestJob: vi.fn(),
  explainDay: vi.fn(),
  updateJob: vi.fn(),
  pinJob: vi.fn(),
  lookupAddress: vi.fn(),
  fetchSkills: vi.fn(),
  fetchJobCategories: vi.fn(),
  createSkill: vi.fn(),
  fetchOrganization: vi.fn(),
}));
vi.mock('../../shared/api/client', () => api);
// Leaflet needs a real browser; the map is checked there.
vi.mock('../../shared/map/PinMap', () => ({ default: () => null }));

const org = { work_start: '07:00:00', work_end: '18:00:00', lat: 30.2, lng: -97.7 };
const skills = [
  { id: 1, name: 'HVAC', description: null },
  { id: 2, name: 'Electricians', description: null },
  { id: 3, name: 'Contractors & Handymen', description: null },
];
const categories = [
  { value: 'hvac', label: 'Heating & Air Conditioning', major_skill_ids: [1], minor_skill_ids: [1, 3] },
  { value: 'electrical', label: 'Electricians', major_skill_ids: [2], minor_skill_ids: [2, 3] },
];

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  api.createJob.mockReset().mockResolvedValue({ id: 9, version: 1 });
  api.fetchAiStatus.mockReset().mockResolvedValue({ enabled: false, intake: false, explain: false });
  api.updateJob.mockReset().mockResolvedValue({ id: 9, version: 2 });
  api.pinJob.mockReset();
  api.lookupAddress.mockReset().mockResolvedValue({ status: 'ok', lat: 30.2, lng: -97.7, label: '1 Main St' });
  api.fetchSkills.mockReset().mockResolvedValue(skills);
  api.fetchJobCategories.mockReset().mockResolvedValue(categories);
  api.fetchOrganization.mockReset().mockResolvedValue(org);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const mount = (job?: JobDetail) =>
  act(async () => root.render(<JobForm job={job} onSaved={() => undefined} onCancel={() => undefined} />));
const labelled = (start: string) => {
  const l = [...host.querySelectorAll('label')].find((x) => x.textContent?.trim().startsWith(start));
  expect(l, start).toBeTruthy();
  return l!.querySelector('input,textarea,select') as HTMLInputElement;
};
const type = async (el: HTMLInputElement, value: string) =>
  act(async () => {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value')!.set!.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  });
const radio = (group: string, text: string) => {
  const r = [...host.querySelectorAll(`[role=radiogroup][aria-label="${group}"] [role=radio]`)].find(
    (x) => x.textContent === text,
  );
  expect(r, `${group}: ${text}`).toBeTruthy();
  return r as HTMLElement;
};
const press = (el: HTMLElement) => act(async () => el.click());
const submit = () =>
  act(async () => {
    host.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  });

async function fillNewJob() {
  await mount();
  await type(labelled('Name'), 'Ada Customer');
  await type(host.querySelector('textarea') as unknown as HTMLInputElement, 'AC is blowing warm air');
  await type(labelled('Address'), '1 Main St, Austin, TX 78701');
  await type(labelled('Day'), '2026-11-20');
}

describe('JobForm priority and any-time', () => {
  it('sends a time window and normal priority by default', async () => {
    await fillNewJob();
    await submit();
    expect(api.createJob).toHaveBeenCalledTimes(1);
    const sent = api.createJob.mock.calls[0][0];
    expect(sent.priority).toBe('normal');
    expect(sent.slot_start).toContain('2026-11-20');
    expect(sent).not.toHaveProperty('any_time_on');
  });

  it('sends the day, and no window, for "Any time that day"', async () => {
    await fillNewJob();
    await press(radio('Time on the day', 'Any time that day'));
    expect(host.textContent).toContain('anywhere in your opening hours (07:00–18:00)');
    expect(host.textContent).not.toContain('Available from');
    await submit();
    const sent = api.createJob.mock.calls[0][0];
    expect(sent.any_time_on).toBe('2026-11-20');
    expect(sent).not.toHaveProperty('slot_start');
    expect(sent).not.toHaveProperty('slot_end');
  });

  it('sends the chosen priority', async () => {
    await fillNewJob();
    await press(radio('Priority', 'High'));
    await submit();
    expect(api.createJob.mock.calls[0][0].priority).toBe('high');
  });

  it('shows the server’s message under the any-time note', async () => {
    const { ApiError } = await import('../../shared/api/http');
    api.createJob.mockRejectedValue(new ApiError(400, { any_time_on: ['Set the opening hours in Organization first.'] }));
    await fillNewJob();
    await press(radio('Time on the day', 'Any time that day'));
    await submit();
    expect(host.textContent).toContain('Set the opening hours in Organization first.');
  });

  it('opens an any-time job in any-time mode and saves it back as a day', async () => {
    const job = {
      id: 9, version: 3, status: 'unassigned', title: 'T', description: 'd', customer_name: 'A',
      customer_phone: null, category: 'hvac', is_urgent: false, priority: 'high', address: '1 Main St',
      postal_code: '78701', slot_is_fixed: false, estimated_duration_minutes: 60,
      slot_start: '2026-11-20T13:00:00Z', slot_end: '2026-11-20T24:00:00Z',
      acceptable_skills: [{ id: 1, name: 'HVAC' }], technician: null, history: [],
    } as unknown as JobDetail;
    await mount(job);
    expect(radio('Time on the day', 'Any time that day').getAttribute('aria-checked')).toBe('true');
    expect(radio('Priority', 'High').getAttribute('aria-checked')).toBe('true');
    await submit();
    const sent = api.updateJob.mock.calls[0][1];
    expect(sent.any_time_on).toMatch(/^2026-11-20$/);
    expect(sent).not.toHaveProperty('slot_start');
    expect(sent.priority).toBe('high');
  });

  it('lets priority change on a planned job while the window stays locked', async () => {
    const job = {
      id: 9, version: 3, status: 'assigned', title: 'T', description: 'd', customer_name: 'A',
      customer_phone: null, category: 'hvac', is_urgent: false, priority: 'normal', address: '1 Main St',
      postal_code: '78701', slot_is_fixed: true, estimated_duration_minutes: 60,
      slot_start: '2026-11-20T15:00:00Z', slot_end: '2026-11-20T17:00:00Z',
      acceptable_skills: [{ id: 1, name: 'HVAC' }], technician: null, history: [],
    } as unknown as JobDetail;
    await mount(job);
    expect((radio('Time on the day', 'Any time that day') as HTMLButtonElement).disabled).toBe(true);
    expect((radio('Priority', 'High') as HTMLButtonElement).disabled).toBe(false);
    await press(radio('Priority', 'High'));
    await submit();
    const sent = api.updateJob.mock.calls[0][1];
    expect(sent.priority).toBe('high');
    expect(sent).not.toHaveProperty('slot_start');
    expect(sent).not.toHaveProperty('any_time_on');
  });
});

// The skills picker shows chosen skills as chips; this reads them as "checked".
const skillBox = (name: string) => ({
  checked: [...host.querySelectorAll('[aria-label="Chosen skills"] li')].some(
    (li) => li.firstChild?.textContent?.trim() === name,
  ),
});
const skillInput = () => host.querySelector('[role=combobox]') as HTMLInputElement;
const pick = async (name: string) => {
  await press(skillInput());
  await press(
    [...host.querySelectorAll('[role=option]')].find((o) => o.textContent === name) as HTMLElement,
  );
};

describe('JobForm minor and major jobs', () => {
  it('is a major job by default and sends that', async () => {
    await fillNewJob();
    await submit();
    expect(api.createJob.mock.calls[0][0].complexity).toBe('major');
  });

  it('sends minor when the dispatcher says so', async () => {
    await fillNewJob();
    await press(radio('How big is the job', 'Minor'));
    await submit();
    expect(api.createJob.mock.calls[0][0].complexity).toBe('minor');
  });

  it('pre-selects the specialist for a major job and adds the helpers for a minor one', async () => {
    await mount();
    await press(radio('Type of work', 'Electricians'));
    expect(skillBox('Electricians').checked).toBe(true);
    expect(skillBox('Contractors & Handymen').checked).toBe(false);
    await press(radio('How big is the job', 'Minor'));
    expect(skillBox('Electricians').checked).toBe(true);
    expect(skillBox('Contractors & Handymen').checked).toBe(true);
    await press(radio('How big is the job', 'Major'));
    expect(skillBox('Contractors & Handymen').checked).toBe(false);
  });

  it('leaves skills to the server until the chips are touched, so the server applies the same rule', async () => {
    await fillNewJob();
    await press(radio('How big is the job', 'Minor'));
    await submit();
    expect(api.createJob.mock.calls[0][0]).not.toHaveProperty('skill_ids');
  });

  it('keeps the dispatcher’s own skill choice when the job size changes', async () => {
    await mount();
    await press(radio('Type of work', 'Electricians'));
    await pick('Contractors & Handymen');
    await press(radio('How big is the job', 'Minor'));
    expect(skillBox('Contractors & Handymen').checked).toBe(true);
    await press(radio('How big is the job', 'Major'));
    expect(skillBox('Contractors & Handymen').checked).toBe(true); // touched: it stays
  });
});

describe('JobForm custom skills', () => {
  const pool = { id: 9, name: 'Pool cleaning', description: null, is_custom: true };

  it('adds a skill that is not listed, selects it, and sends it with the job', async () => {
    api.createSkill.mockReset().mockResolvedValue(pool);
    await fillNewJob();
    await type(skillInput(), 'Pool cleaning');
    await press(
      [...host.querySelectorAll('[role=option]')].find((o) =>
        o.textContent?.startsWith('Add “Pool cleaning”'),
      ) as HTMLElement,
    );
    expect(skillBox('Pool cleaning').checked).toBe(true);
    await submit();
    expect(api.createJob.mock.calls[0][0].skill_ids).toContain(9);
  });
});

describe('JobForm a kind of work that is not on the list', () => {
  const solar = { id: 12, name: 'Solar panel install', description: null, is_custom: true };
  const typeBox = () => host.querySelector('#new-work-type') as HTMLInputElement;
  const somethingElse = () => radio('Type of work', 'Something else…');

  it('names it, saves it as a skill, selects it and sends the job as "other" with that skill', async () => {
    api.createSkill.mockReset().mockResolvedValue(solar);
    await fillNewJob();
    await press(somethingElse());
    await type(typeBox(), 'Solar panel install');
    await press(
      [...host.querySelectorAll('button')].find((b) => b.textContent === 'Add') as HTMLElement,
    );
    expect(api.createSkill).toHaveBeenCalledWith('Solar panel install');
    expect(radio('Type of work', 'Solar panel install').getAttribute('aria-checked')).toBe('true');
    expect(skillBox('Solar panel install').checked).toBe(true);
    await submit();
    const sent = api.createJob.mock.calls[0][0];
    expect(sent.category).toBe('other');
    expect(sent.skill_ids).toEqual([12]);
    expect(sent.complexity).toBe('major');
    expect(sent.title).toBe('AC is blowing warm air'); // title still comes from the problem
  });

  it('lists the kinds of work the organization already added, and picking one sets its skill', async () => {
    api.fetchSkills.mockResolvedValue([...skills, solar]);
    await fillNewJob();
    await press(radio('Type of work', 'Solar panel install'));
    await submit();
    const sent = api.createJob.mock.calls[0][0];
    expect([sent.category, sent.skill_ids]).toEqual(['other', [12]]);
  });

  it('is always sent as a major job, even if "Minor" was picked before', async () => {
    api.fetchSkills.mockResolvedValue([...skills, solar]);
    await fillNewJob();
    await press(radio('How big is the job', 'Minor'));
    await press(radio('Type of work', 'Solar panel install'));
    await submit();
    expect(api.createJob.mock.calls[0][0].complexity).toBe('major');
  });

  it('hides "how big" for it, and going back to a trade follows that trade again', async () => {
    api.fetchSkills.mockResolvedValue([...skills, solar]);
    await mount();
    await press(radio('Type of work', 'Solar panel install'));
    expect(host.querySelector('[aria-label="How big is the job"]')?.hasAttribute('hidden')).toBe(true);
    await press(radio('Type of work', 'Electricians'));
    expect(host.querySelector('[aria-label="How big is the job"]')?.hasAttribute('hidden')).toBe(false);
    expect(skillBox('Electricians').checked).toBe(true);
    expect(skillBox('Solar panel install').checked).toBe(false);
  });

  it('Enter in the name box adds it and does not submit the job', async () => {
    api.createSkill.mockReset().mockResolvedValue(solar);
    await fillNewJob();
    await press(somethingElse());
    await type(typeBox(), 'Solar panel install');
    const enter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true });
    await act(async () => typeBox().dispatchEvent(enter));
    expect(enter.defaultPrevented).toBe(true);
    expect(api.createSkill).toHaveBeenCalledTimes(1);
    expect(api.createJob).not.toHaveBeenCalled();
  });

  it('shows why a name was refused and keeps what was typed', async () => {
    const { ApiError } = await import('../../shared/api/http');
    api.createSkill.mockReset().mockRejectedValue(new ApiError(400, { name: ['Use 2 to 60 characters.'] }));
    await fillNewJob();
    await press(somethingElse());
    await type(typeBox(), 'x');
    await press(
      [...host.querySelectorAll('button')].find((b) => b.textContent === 'Add') as HTMLElement,
    );
    expect(host.querySelector('[role=alert]')?.textContent).toContain('Use 2 to 60 characters.');
    expect(typeBox().value).toBe('x');
  });
});

describe('JobForm tells you what is missing', () => {
  const invalid = () => [...host.querySelectorAll('[aria-invalid="true"]')];

  it('does not send an empty form, marks each empty required field and lists them', async () => {
    await mount();
    await submit();
    expect(api.createJob).not.toHaveBeenCalled();
    expect(invalid()).toHaveLength(4); // name, problem, address and the day
    expect(host.textContent).toContain('Enter the customer’s name.');
    expect(host.textContent).toContain('Describe the problem in a sentence.');
    expect(host.textContent).toContain('Enter the address.');
    expect(host.textContent).toContain('The job is not created yet: check Name, Problem, Address and Day above.');
  });

  it('puts the cursor on the first field that needs attention', async () => {
    vi.useFakeTimers();
    try {
      await mount();
      await submit();
      await act(async () => vi.runAllTimers());
      expect(document.activeElement).toBe(labelled('Name'));
    } finally {
      vi.useRealTimers();
    }
  });

  it('clears the mark once the field is filled in and the form is sent again', async () => {
    await mount();
    await submit();
    await type(labelled('Name'), 'Ada Customer');
    await type(host.querySelector('textarea') as unknown as HTMLInputElement, 'No heat');
    await type(labelled('Address'), '1 Main St, Austin, TX 78701');
    await type(labelled('Day'), '2026-11-20');
    await submit();
    expect(invalid()).toHaveLength(0);
    expect(api.createJob).toHaveBeenCalledTimes(1);
  });

  it('opens the closed "Set automatically" block when a skill is missing', async () => {
    await fillNewJob();
    await press(host.querySelector('[aria-label="Remove HVAC"]') as HTMLElement);
    await submit();
    expect(api.createJob).not.toHaveBeenCalled();
    expect(host.querySelector('details')?.hasAttribute('open')).toBe(true);
    expect(host.textContent).toContain('Select at least one skill.');
    expect(host.textContent).toContain('check Skills above');
  });

  it('marks a field the server refused, and names it in the summary', async () => {
    const { ApiError } = await import('../../shared/api/http');
    api.createJob.mockRejectedValue(new ApiError(400, { address: ['Could not find that address.'] }));
    await fillNewJob();
    await submit();
    expect(invalid().length).toBeGreaterThan(0);
    expect(host.textContent).toContain('check Address above');
  });
});

describe('JobForm AI suggestion', () => {
  it('shows the server’s reason when the suggestion fails, and keeps the form', async () => {
    api.fetchAiStatus.mockResolvedValue({ enabled: true, intake: true, explain: true });
    api.suggestJob.mockRejectedValue(
      new ApiError(503, { detail: 'AI assist is not available right now (provider answered 404). Fill the form by hand.' }),
    );
    await fillNewJob();
    const button = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Suggest the details from the problem')!;
    await press(button);
    expect(host.textContent).toContain('provider answered 404');
    expect(labelled('Name').value).toBe('Ada Customer');
  });

  it('falls back to a plain note when the failure has no message', async () => {
    api.fetchAiStatus.mockResolvedValue({ enabled: true, intake: true, explain: true });
    api.suggestJob.mockRejectedValue(new Error('network'));
    await fillNewJob();
    const button = [...host.querySelectorAll('button')].find((b) => b.textContent === 'Suggest the details from the problem')!;
    await press(button);
    expect(host.textContent).toContain('No suggestion this time');
  });
});
