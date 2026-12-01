// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { LiveDay } from '../../shared/api/models';

const api = vi.hoisted(() => ({ fetchLive: vi.fn(), fetchTechnicians: vi.fn() }));
vi.mock('../../shared/api/client', () => api);
vi.mock('../../shared/usePolling', () => ({ usePolling: vi.fn() }));
const shown = vi.hoisted(() => ({
  routes: [] as { id: number; name: string }[],
  selectedId: null as number | null,
}));
vi.mock('../../shared/map/LiveMap', () => ({
  default: (p: { routes: { id: number; name: string }[]; selectedId: number | null }) => {
    shown.routes = p.routes;
    shown.selectedId = p.selectedId;
    return <div data-testid="map">{p.routes.map((r) => r.name).join(',')}</div>;
  },
}));

import LiveView from './LiveView';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  vi.resetAllMocks();
  api.fetchTechnicians.mockResolvedValue([{ id: 1 }, { id: 2 }]);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const stop = (job_id: number, title: string, state: string) => ({
  job_id,
  title,
  status: 'assigned',
  state,
  lat: 30,
  lng: -97,
  arrived_at: state === 'done' ? '2026-11-02T15:00:00Z' : null,
  completed_at: state === 'done' ? '2026-11-02T16:00:00Z' : null,
  estimated_arrival: null,
});
const DAY = {
  date: '2026-11-02',
  as_of: '',
  office: { lat: 30, lng: -97 },
  technicians: [
    {
      id: 1,
      name: 'Sam Tech',
      position: {
        kind: 'job',
        lat: 30,
        lng: -97,
        at: '2026-11-02T16:00:00Z',
        job_id: 1,
        label: 'Finished Fix AC',
      },
      stops: [stop(1, 'Fix AC', 'done'), stop(2, 'Leaky tap', 'next')],
    },
    { id: 2, name: 'Ida Tech', position: null, stops: [stop(3, 'Boiler', 'next')] },
  ],
} as unknown as LiveDay;

const mount = () => act(async () => root.render(<LiveView />));
const click = (el: Element) => act(async () => (el as HTMLElement).click());

describe('LiveView', () => {
  it('shows every technician with progress and the last logged action', async () => {
    api.fetchLive.mockResolvedValue(DAY);
    await mount();
    expect(host.textContent).toContain('1 of 2 done · Finished Fix AC at');
    expect(host.textContent).toContain('0 of 1 done');
    expect(host.textContent).toContain('not from GPS');
    expect(shown.routes.map((r) => r.name)).toEqual(['Sam Tech', 'Ida Tech']);
  });

  it('filters to one technician', async () => {
    api.fetchLive.mockResolvedValue(DAY);
    await mount();
    const select = host.querySelector('select')!;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!.call(select, '2');
      select.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(shown.routes.map((r) => r.name)).toEqual(['Ida Tech']);
  });

  it('highlights a technician and lists their stops when clicked', async () => {
    api.fetchLive.mockResolvedValue(DAY);
    await mount();
    await click(host.querySelector('ul[aria-label="Technicians"] button')!);
    expect(shown.selectedId).toBe(1);
    expect(host.textContent).toContain('Sam Tech: today’s stops');
    expect(host.textContent).toContain('1. Fix AC');
    expect(host.textContent).toContain('2. Leaky tap');
    await click(host.querySelector('ul[aria-label="Technicians"] button')!);
    expect(shown.selectedId).toBeNull();
  });

  it('says so when nobody has a job today', async () => {
    api.fetchLive.mockResolvedValue({ ...DAY, technicians: [] });
    await mount();
    expect(host.textContent).toContain('No technician has a located job today.');
  });

  it('keeps the last picture when a refresh fails', async () => {
    api.fetchLive.mockResolvedValueOnce(DAY).mockRejectedValueOnce(new Error('down'));
    await mount();
    await click([...host.querySelectorAll('button')].find((b) => b.textContent === 'Refresh')!);
    expect(host.textContent).toContain('Could not refresh. Showing the last update');
    expect(host.textContent).toContain('Sam Tech');
  });
});
