// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Dashboard } from '../../shared/api/models';
import DashboardPage from './DashboardPage';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ fetchDashboard: vi.fn(), fetchScheduleMetrics: vi.fn() }));
vi.mock('../../shared/api/client', () => api);
vi.mock('../../auth/useAuth', () => ({
  useAuth: () => ({ user: { organization: { timezone: 'America/Chicago' }, role: 'dispatcher' } }),
}));

const week = (jobs = 0) =>
  [2, 3, 4, 5, 6, 7, 8].map((d) => ({
    date: `2026-11-0${d}`,
    jobs: d === 2 ? jobs : 0,
    unassigned: d === 2 ? jobs : 0,
  }));

const full: Dashboard = {
  date: '2026-11-02',
  total: 4,
  counts: {
    unassigned: 2,
    assigned: 1,
    ongoing: 0,
    completed: 1,
    incomplete: 0,
    failed: 0,
    canceled: 0,
  },
  urgent_waiting: 1,
  technicians: [
    { id: 1, name: 'Sam Tech', jobs: 2, done: 1, minutes: 135 },
    { id: 2, name: 'Idle Ida', jobs: 0, done: 0, minutes: 0 },
  ],
  attention: [
    { id: 7, title: 'Fix AC', status: 'unassigned', priority: 'high', customer_name: 'Ada', note: 'Left ongoing since 29 Nov' },
    { id: 8, title: 'Leaky tap', status: 'unassigned', priority: 'normal', customer_name: 'Bo', note: '' },
  ],
  week: week(2),
};
const empty: Dashboard = {
  ...full,
  total: 0,
  counts: {},
  urgent_waiting: 0,
  technicians: [],
  attention: [],
  week: week(0),
};

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-11-02T18:00:00Z'));
  api.fetchDashboard.mockReset().mockResolvedValue(full);
  api.fetchScheduleMetrics.mockReset().mockResolvedValue({
    plan_date: '2026-11-02',
    jobs: 0,
    in_queue: 0,
    plan: {},
    baseline: {},
  });
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.useRealTimers();
});

const mount = (url = '/dashboard') =>
  act(async () => {
    root.render(
      <MemoryRouter initialEntries={[url]}>
        <DashboardPage />
      </MemoryRouter>,
    );
  });
const text = () => host.textContent ?? '';

describe('DashboardPage', () => {
  it('shows today by default and asks the server for that day', async () => {
    await mount();
    expect(api.fetchDashboard).toHaveBeenCalledWith('2026-11-02', '2026-11-02');
    expect(text()).toContain('Monday, November 2 (today)');
  });

  it('shows the counts, with the high-priority note', async () => {
    await mount();
    const tiles = [...host.querySelectorAll('[aria-label="Jobs on this day"] li')].map(
      (li) => li.textContent,
    );
    expect(tiles[0]).toContain('4Jobs');
    expect(tiles[1]).toContain('2Waiting for a technician1 high priority');
    expect(tiles[4]).toContain('1Done');
  });

  it('lists the jobs that need a look, each linking to its page', async () => {
    await mount();
    const links = [...host.querySelectorAll('a')].filter((a) =>
      a.getAttribute('href')?.startsWith('/jobs/'),
    );
    expect(links.map((a) => a.getAttribute('href'))).toEqual(['/jobs/7', '/jobs/8']);
    expect(links[0].textContent).toContain('High priority');
    expect(links[0].textContent).toContain('Unassigned');
  });

  it('shows the note under a job that needs a look', async () => {
    await mount();
    expect(host.textContent).toContain('Left ongoing since 29 Nov');
  });

  it('shows each technician’s load, and says an idle one has no jobs', async () => {
    await mount();
    expect(text()).toContain('Sam Tech');
    expect(text()).toContain('1 of 2 done · 2 h 15 min booked');
    expect(text()).toContain('No jobs');
  });

  it('says so for an empty day', async () => {
    api.fetchDashboard.mockResolvedValue(empty);
    await mount();
    expect(text()).toContain('No jobs on this day.');
    expect(text()).toContain('No active technicians yet.');
  });

  it('says every job is covered when none is waiting', async () => {
    api.fetchDashboard.mockResolvedValue({
      ...full,
      attention: [],
      counts: { ...full.counts, unassigned: 0 },
    });
    await mount();
    expect(text()).toContain('Nothing is waiting.');
  });

  it('opens a day from the week strip, and from the link in the address', async () => {
    await mount();
    const day = [...host.querySelectorAll('[aria-pressed]')].find((b) =>
      b.textContent?.includes('Nov 4'),
    );
    await act(async () => (day as HTMLElement).click());
    expect(api.fetchDashboard).toHaveBeenLastCalledWith('2026-11-04', '2026-11-02');
    await act(async () => root.unmount());
    root = createRoot(host);
    await mount('/dashboard?date=2026-11-03');
    expect(api.fetchDashboard).toHaveBeenLastCalledWith('2026-11-03', '2026-11-03');
  });

  it('keeps the 7-day strip still when you click a day inside it', async () => {
    await mount();
    const days = () =>
      [...host.querySelectorAll('[aria-pressed]')].map((b) => b.textContent?.slice(0, 9));
    const before = days();
    const day = [...host.querySelectorAll('[aria-pressed]')].find((b) =>
      b.textContent?.includes('Nov 7'),
    );
    await act(async () => (day as HTMLElement).click());
    expect(api.fetchDashboard).toHaveBeenLastCalledWith('2026-11-07', '2026-11-02');
    expect(days()).toEqual(before);
    expect(host.querySelector('[aria-pressed="true"]')?.textContent).toContain('Nov 7');
  });

  it('moves the strip only when the chosen day is outside it', async () => {
    await mount();
    const box = host.querySelector('input[type=date]') as HTMLInputElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(
        box,
        '2026-11-20',
      );
      box.dispatchEvent(new Event('input', { bubbles: true }));
    });
    expect(api.fetchDashboard).toHaveBeenLastCalledWith('2026-11-20', '2026-11-20');
  });

  it('links to the planner for the day on view', async () => {
    await mount('/dashboard?date=2026-11-03');
    const plan = [...host.querySelectorAll('a')].find((a) => a.textContent === 'Plan this day');
    expect(plan?.getAttribute('href')).toBe('/plan?date=2026-11-03');
  });

  // TEMPORARILY HIDDEN with the panel (ADR-030). Restore together with MetricsPanel.
  it.skip('holds the planner-vs-round-robin comparison, with a hint when nothing is planned', async () => {
    await mount();
    expect(api.fetchScheduleMetrics).toHaveBeenCalledWith('2026-11-02');
    expect(text()).toContain('Planner vs round-robin');
    expect(text()).toContain('Once jobs are planned for this day');
  });

  it('does not show the planner-vs-round-robin comparison for now', async () => {
    await mount();
    expect(api.fetchScheduleMetrics).not.toHaveBeenCalled();
    expect(text()).not.toContain('round-robin');
  });

  it('says it could not load, rather than showing zeros', async () => {
    api.fetchDashboard.mockRejectedValue(new Error('offline'));
    await mount();
    expect(host.querySelector('[role=alert]')?.textContent).toContain(
      'Could not load the dashboard',
    );
    expect(host.querySelector('[aria-label="Jobs on this day"]')).toBeNull();
  });
});
