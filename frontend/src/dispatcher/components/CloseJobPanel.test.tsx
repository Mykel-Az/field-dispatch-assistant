// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { JobDetail } from '../../shared/api/models';

const api = vi.hoisted(() => ({ closeJob: vi.fn(), setFollowUp: vi.fn() }));
vi.mock('../../shared/api/client', () => api);

import { CloseJobPanel, FollowUpPanel } from './CloseJobPanel';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  vi.resetAllMocks();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const JOB = { id: 7, version: 4, status: 'ongoing', follow_up_date: null } as unknown as JobDetail;
const DONE = { ...JOB, status: 'completed' } as JobDetail;

const set = (el: Element, value: string) =>
  act(() => {
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  });
const press = (label: string) =>
  act(async () => {
    [...host.querySelectorAll('button')].find((b) => b.textContent === label)!.click();
  });
const submit = () =>
  act(async () => {
    host
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  });

describe('CloseJobPanel', () => {
  it('closes as completed with the job version', async () => {
    api.closeJob.mockResolvedValue(DONE);
    const onChanged = vi.fn();
    await act(async () => root.render(<CloseJobPanel job={JOB} onChanged={onChanged} />));
    await press('Close job');
    await submit();
    expect(api.closeJob).toHaveBeenCalledWith(7, { version: 4, outcome: 'completed' });
    expect(onChanged).toHaveBeenCalledWith(DONE);
  });

  it('needs a reason and sends the day when not finished', async () => {
    api.closeJob.mockResolvedValue(DONE);
    await act(async () => root.render(<CloseJobPanel job={JOB} onChanged={vi.fn()} />));
    await press('Close job');
    await act(async () =>
      (host.querySelectorAll('input[type="radio"]')[1] as HTMLInputElement).click(),
    );
    await submit();
    expect(host.textContent).toContain('Say what happened.');
    expect(api.closeJob).not.toHaveBeenCalled();
    set(host.querySelector('textarea')!, 'Phone died');
    set(host.querySelector('input[type="date"]')!, '2030-01-05');
    await submit();
    expect(api.closeJob).toHaveBeenCalledWith(7, {
      version: 4,
      outcome: 'incomplete',
      reason: 'Phone died',
      follow_up_date: '2030-01-05',
    });
  });
});

describe('FollowUpPanel', () => {
  it('changes the day with the job version', async () => {
    const job = {
      ...JOB,
      status: 'incomplete',
      follow_up_date: '2030-01-02',
    } as unknown as JobDetail;
    api.setFollowUp.mockResolvedValue(job);
    await act(async () => root.render(<FollowUpPanel job={job} onChanged={vi.fn()} />));
    expect(host.textContent).toContain('To be done on 2030-01-02');
    set(host.querySelector('input[type="date"]')!, '2030-01-09');
    await submit();
    expect(api.setFollowUp).toHaveBeenCalledWith(7, 4, '2030-01-09');
  });
});
