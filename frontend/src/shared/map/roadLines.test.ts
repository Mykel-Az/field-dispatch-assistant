import { beforeEach, describe, expect, it, vi } from 'vitest';
import { forgetRoadLines, lineKey, roadLine, type Point } from './roadLines';

const api = vi.hoisted(() => ({ fetchRoadLine: vi.fn() }));
vi.mock('../api/client', () => api);

const A: Point = [30.26, -97.74];
const B: Point = [30.3, -97.76];
const ROAD: Point[] = [A, [30.28, -97.75], B];

beforeEach(() => {
  forgetRoadLines();
  api.fetchRoadLine.mockReset().mockResolvedValue(ROAD);
});

describe('roadLine', () => {
  it('asks the server and returns the road line', async () => {
    expect(await roadLine([A, B])).toEqual(ROAD);
    expect(api.fetchRoadLine).toHaveBeenCalledWith([A, B]);
  });

  it('asks once for the same stops, even from two places at once', async () => {
    const [x, y] = await Promise.all([roadLine([A, B]), roadLine([[...A], [...B]] as Point[])]);
    expect(x).toEqual(ROAD);
    expect(y).toEqual(ROAD);
    expect(api.fetchRoadLine).toHaveBeenCalledTimes(1);
  });

  it('does not ask for fewer than two stops or more than 25', async () => {
    expect(await roadLine([A])).toBeNull();
    expect(await roadLine(Array.from({ length: 26 }, () => A))).toBeNull();
    expect(api.fetchRoadLine).not.toHaveBeenCalled();
  });

  it('keeps the straight line (null) when there is no road service, and asks again later', async () => {
    api.fetchRoadLine.mockResolvedValue(null);
    expect(await roadLine([A, B])).toBeNull();
    api.fetchRoadLine.mockResolvedValue(ROAD);
    expect(await roadLine([A, B])).toEqual(ROAD);
    expect(api.fetchRoadLine).toHaveBeenCalledTimes(2);
  });

  it('turns a failed request into null, not an error, and asks again later', async () => {
    api.fetchRoadLine.mockRejectedValue(new Error('network'));
    expect(await roadLine([A, B])).toBeNull();
    api.fetchRoadLine.mockResolvedValue(ROAD);
    expect(await roadLine([A, B])).toEqual(ROAD);
  });

  it('treats a different order of the same stops as a different line', () => {
    expect(lineKey([A, B])).not.toBe(lineKey([B, A]));
  });
});
