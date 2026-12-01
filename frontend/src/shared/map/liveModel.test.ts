import { describe, expect, it } from 'vitest';
import type { LiveDay, Technician } from '../api/models';
import { TECH_COLORS } from '../../dispatcher/plan/planMapModel';
import { buildLive, mix, remainingColor, travelledColor } from './liveModel';

const stop = (job_id: number, state: string, lat: number) =>
  ({
    job_id,
    title: `J${job_id}`,
    status: 'assigned',
    state,
    lat,
    lng: -97,
    arrived_at: null,
    completed_at: null,
    estimated_arrival: null,
  }) as LiveDay['technicians'][number]['stops'][number];

const TECHS = [{ id: 5 }, { id: 9 }] as Technician[];
const day = (
  technicians: LiveDay['technicians'],
  office: LiveDay['office'] = { lat: 30, lng: -97 },
) => ({ date: '2026-11-02', as_of: '', office, technicians }) as LiveDay;
const tech = (
  id: number,
  stops: LiveDay['technicians'][number]['stops'],
  position = null as never,
) => ({ id, name: `T${id}`, position, stops }) as LiveDay['technicians'][number];

describe('buildLive', () => {
  it('joins the office to the places visited, and the last place to the stops still to go', () => {
    const pos = { kind: 'job', lat: 30.2, lng: -97, at: 'x', job_id: 1, label: 'Finished J1' };
    const [route] = buildLive(
      day([
        tech(
          5,
          [stop(1, 'done', 30.2), stop(2, 'next', 30.3), stop(3, 'todo', 30.4)],
          pos as never,
        ),
      ]),
      TECHS,
    );
    expect(route.travelled).toEqual([
      [30, -97],
      [30.2, -97],
    ]);
    expect(route.remaining).toEqual([
      [30.2, -97],
      [30.3, -97],
      [30.4, -97],
    ]);
    expect(route.done).toBe(1);
  });

  it('draws nothing travelled before the first arrival, and starts the rest at the office', () => {
    const [route] = buildLive(
      day([tech(5, [stop(1, 'next', 30.2), stop(2, 'todo', 30.3)])]),
      TECHS,
    );
    expect(route.travelled).toEqual([]);
    expect(route.remaining).toEqual([
      [30, -97],
      [30.2, -97],
      [30.3, -97],
    ]);
  });

  it('has nothing left to draw when every stop is visited', () => {
    const pos = { kind: 'job', lat: 30.3, lng: -97, at: 'x', job_id: 2, label: 'x' };
    const [route] = buildLive(
      day([tech(5, [stop(1, 'done', 30.2), stop(2, 'tried', 30.3)], pos as never)]),
      TECHS,
    );
    expect(route.remaining).toEqual([]);
    expect(route.travelled).toHaveLength(3);
  });

  it('works without an office', () => {
    const [route] = buildLive(day([tech(5, [stop(1, 'next', 30.2)])], null), TECHS);
    expect(route.remaining).toEqual([]); // one point is a marker, not a line
  });

  it('keeps one colour per technician and can show just one', () => {
    const d = day([tech(5, [stop(1, 'next', 30.2)]), tech(9, [stop(2, 'next', 30.3)])]);
    const all = buildLive(d, TECHS);
    expect(all.map((r) => r.color)).toEqual([TECH_COLORS[0], TECH_COLORS[1]]);
    expect(buildLive(d, TECHS, 9).map((r) => r.id)).toEqual([9]);
  });
});

describe('colours', () => {
  it('mixes', () => {
    expect(mix('#000000', '#ffffff', 0.5)).toBe('#808080');
    expect(mix('#102030', '#ffffff', 0)).toBe('#102030');
  });
  it('the part still to go is darker than the part travelled', () => {
    const lum = (hex: string) =>
      [1, 3, 5].reduce((sum, i) => sum + parseInt(hex.slice(i, i + 2), 16), 0);
    for (const c of TECH_COLORS)
      expect(lum(remainingColor(c))).toBeLessThan(lum(travelledColor(c)));
  });
});
