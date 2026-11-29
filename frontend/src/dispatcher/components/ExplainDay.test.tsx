// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ExplainDay from './ExplainDay';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ fetchAiStatus: vi.fn(), explainDay: vi.fn() }));
vi.mock('../../shared/api/client', () => api);

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  api.fetchAiStatus.mockReset().mockResolvedValue({ enabled: true, intake: true, explain: true });
  api.explainDay.mockReset();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const show = async () => {
  await act(async () => root.render(<ExplainDay date="2026-11-02" />));
};
const button = () => host.querySelector('button');

describe('ExplainDay', () => {
  it('shows nothing when AI assist is off', async () => {
    api.fetchAiStatus.mockResolvedValue({ enabled: false, intake: false, explain: false });
    await show();
    expect(host.innerHTML).toBe('');
  });

  it('shows nothing when the status call fails', async () => {
    api.fetchAiStatus.mockRejectedValue(new Error('x'));
    await show();
    expect(host.innerHTML).toBe('');
  });

  it('says who worded the summary', async () => {
    api.explainDay.mockResolvedValue({ text: 'Planned 1 job.', source: 'template' });
    await show();
    await act(async () => button()?.click());
    expect(host.textContent).toContain('Planned 1 job.');
    expect(host.textContent).toContain('standard wording');
  });

  it('survives a failed call', async () => {
    api.explainDay.mockRejectedValue(new Error('x'));
    await show();
    await act(async () => button()?.click());
    expect(host.textContent).toContain('Could not summarise');
  });
});
