// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import RoadPolyline from './RoadPolyline';
import { forgetRoadLines, type Point } from './roadLines';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const api = vi.hoisted(() => ({ fetchRoadLine: vi.fn() }));
vi.mock('../api/client', () => api);
const drawn = vi.hoisted(() => ({
  calls: [] as { positions: unknown; pathOptions: Record<string, unknown> }[],
}));
vi.mock('react-leaflet', () => ({
  Polyline: (props: { positions: unknown; pathOptions: Record<string, unknown> }) => {
    drawn.calls.push(props);
    return null;
  },
}));

const STRAIGHT: Point[] = [
  [30.26, -97.74],
  [30.3, -97.76],
];
const ROAD: Point[] = [STRAIGHT[0], [30.28, -97.75], STRAIGHT[1]];

let root: Root;
let host: HTMLElement;
beforeEach(() => {
  forgetRoadLines();
  drawn.calls = [];
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const last = () => drawn.calls[drawn.calls.length - 1];
const show = () =>
  act(async () => root.render(<RoadPolyline positions={STRAIGHT} color="#0f766e" />));

describe('RoadPolyline', () => {
  it('draws the straight dashed line first and the solid road line once it arrives', async () => {
    api.fetchRoadLine.mockResolvedValue(ROAD);
    await show();
    expect(drawn.calls[0].positions).toEqual(STRAIGHT);
    expect(drawn.calls[0].pathOptions.dashArray).toBe('8 8');
    expect(last().positions).toEqual(ROAD);
    expect(last().pathOptions.dashArray).toBeUndefined();
    expect(last().pathOptions.color).toBe('#0f766e');
  });

  it('keeps the straight dashed line when there is no road service', async () => {
    api.fetchRoadLine.mockResolvedValue(null);
    await show();
    expect(last().positions).toEqual(STRAIGHT);
    expect(last().pathOptions.dashArray).toBe('8 8');
  });

  it('keeps the straight dashed line when the request fails', async () => {
    api.fetchRoadLine.mockRejectedValue(new Error('down'));
    await show();
    expect(last().positions).toEqual(STRAIGHT);
    expect(last().pathOptions.dashArray).toBe('8 8');
  });

  it('goes back to the dashed line while a different set of stops is loading', async () => {
    api.fetchRoadLine
      .mockResolvedValueOnce(ROAD)
      .mockImplementationOnce(() => new Promise(() => undefined));
    await show();
    expect(last().positions).toEqual(ROAD);
    const other: Point[] = [STRAIGHT[0], [30.4, -97.8]];
    await act(async () => root.render(<RoadPolyline positions={other} color="#0f766e" />));
    expect(last().positions).toEqual(other);
    expect(last().pathOptions.dashArray).toBe('8 8');
  });
});
