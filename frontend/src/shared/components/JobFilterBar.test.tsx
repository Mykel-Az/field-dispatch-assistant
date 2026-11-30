// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NO_FILTERS } from '../filters';
import JobFilterBar from './JobFilterBar';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ fetchTechnicians: vi.fn() }));
vi.mock('../api/client', () => api);

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  vi.useFakeTimers();
  api.fetchTechnicians.mockReset().mockResolvedValue([]);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.useRealTimers();
});

const box = () => host.querySelector<HTMLInputElement>('input[type="search"]')!;
const typeInto = (value: string) =>
  act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(box(), value);
    box().dispatchEvent(new Event('input', { bubbles: true }));
  });

describe('JobFilterBar title search', () => {
  it('asks once, 300 ms after the last key', async () => {
    const onChange = vi.fn();
    await act(async () => root.render(<JobFilterBar value={NO_FILTERS} onChange={onChange} onClear={() => undefined} />));
    await typeInto('boi');
    await typeInto('boiler');
    await act(async () => vi.advanceTimersByTime(299));
    expect(onChange).not.toHaveBeenCalled();
    await act(async () => vi.advanceTimersByTime(1));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith({ ...NO_FILTERS, search: 'boiler' });
  });

  it('shows the search from the address bar and follows a Clear', async () => {
    const render = (search: string) =>
      act(async () =>
        root.render(<JobFilterBar value={{ ...NO_FILTERS, search }} onChange={() => undefined} onClear={() => undefined} />),
      );
    await render('sink');
    expect(box().value).toBe('sink');
    await render('');
    expect(box().value).toBe('');
  });
});
