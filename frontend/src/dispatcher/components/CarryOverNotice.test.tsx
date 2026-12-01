// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { CarryOverNotice } from './CarryOverNotice';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});
const show = (attention_reason: string, carried_over_count: number) =>
  act(() => root.render(<CarryOverNotice job={{ attention_reason, carried_over_count }} />));

describe('CarryOverNotice', () => {
  it('says nothing for a job that was never moved', () => {
    show('', 0);
    expect(host.textContent).toBe('');
  });
  it('says how many times it was carried over', () => {
    show('', 1);
    expect(host.textContent).toBe('Carried over 1 time');
    show('', 2);
    expect(host.textContent).toBe('Carried over 2 times');
  });
  it('gives the reason and what to do', () => {
    show('Missed its appointment', 0);
    expect(host.textContent).toBe('Missed its appointment. Give it a new day or cancel it.');
    show('Carried over 3 times', 3);
    expect(host.textContent).toBe('Carried over 3 times. Give it a new day or cancel it.');
  });
});
