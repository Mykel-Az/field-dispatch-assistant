import { describe, expect, it } from 'vitest';

import { addDays, hoursText, loadWidths, tilesFor } from './dashboardModel';
const counts = {
  unassigned: 3,
  assigned: 4,
  ongoing: 1,
  completed: 2,
  incomplete: 1,
  canceled: 5,
};

describe('tilesFor', () => {
  it('reads each number from its own status and counts what the list shows: waiting plus incomplete', () => {
    const t = Object.fromEntries(
      tilesFor({ total: 18, counts, urgent_waiting: 2 }).map((x) => [x.key, x]),
    );
    expect(t.total.value).toBe(18);
    expect(t.total.note).toBe('5 canceled');
    expect(t.unassigned.value).toBe(3);
    expect(t.unassigned.note).toBe('2 high priority');
    expect(t.assigned.value).toBe(4);
    expect(t.ongoing.value).toBe(1);
    expect(t.completed.value).toBe(2);
    expect(t.look.value).toBe(4); // 3 waiting + 1 incomplete, the same jobs the list shows
  });
  it('adds no notes when there is nothing to say, and survives missing statuses', () => {
    const t = tilesFor({ total: 0, counts: {}, urgent_waiting: 0 });
    expect(t.every((x) => x.value === 0 && x.note === undefined)).toBe(true);
    expect(t.map((x) => x.key)).toEqual([
      'total',
      'unassigned',
      'assigned',
      'ongoing',
      'completed',
      'look',
    ]);
  });
});

describe('loadWidths', () => {
  it('makes the busiest 100% and scales the rest', () => {
    expect(loadWidths([120, 60, 0])).toEqual([100, 50, 0]);
  });
  it('shows a sliver for a small booking, and nothing when nobody is booked', () => {
    expect(loadWidths([1000, 5])).toEqual([100, 3]);
    expect(loadWidths([0, 0])).toEqual([0, 0]);
    expect(loadWidths([])).toEqual([]);
  });
});

describe('hoursText', () => {
  it('says hours and minutes the short way', () => {
    expect(hoursText(0)).toBe('0 min');
    expect(hoursText(45)).toBe('45 min');
    expect(hoursText(60)).toBe('1 h');
    expect(hoursText(135)).toBe('2 h 15 min');
  });
});

describe('addDays', () => {
  it('counts calendar days across month and year ends and leap days', () => {
    expect(addDays('2026-11-02', 6)).toBe('2026-11-08');
    expect(addDays('2026-11-28', 3)).toBe('2026-12-01');
    expect(addDays('2026-12-30', 3)).toBe('2027-01-02');
    expect(addDays('2028-02-28', 1)).toBe('2028-02-29');
    expect(addDays('2026-03-08', 1)).toBe('2026-03-09'); // a clock change is not a day short
  });
});
