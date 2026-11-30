import type { Dashboard } from '../../shared/api/models';
import { durationText } from '../../shared/duration';

export interface Tile {
  key: string;
  label: string;
  value: number;
  /** Tailwind class of the coloured edge: the same colours as the status badges. */
  edge: string;
  note?: string;
}

/** The six numbers at the top: how many jobs, and where each stands. */
export function tilesFor(d: Pick<Dashboard, 'total' | 'counts' | 'urgent_waiting'>): Tile[] {
  const c = d.counts;
  // The same jobs the "Needs a look" list shows: waiting for a technician, or incomplete.
  const needsLook = (c.unassigned ?? 0) + (c.incomplete ?? 0);
  return [
    {
      key: 'total',
      label: 'Jobs',
      value: d.total,
      edge: 'bg-line-strong',
      note: c.canceled ? `${c.canceled} canceled` : undefined,
    },
    {
      key: 'unassigned',
      label: 'Waiting for a technician',
      value: c.unassigned ?? 0,
      edge: 'bg-st-unassigned',
      note: d.urgent_waiting > 0 ? `${d.urgent_waiting} high priority` : undefined,
    },
    { key: 'assigned', label: 'Assigned', value: c.assigned ?? 0, edge: 'bg-st-assigned' },
    { key: 'ongoing', label: 'In progress', value: c.ongoing ?? 0, edge: 'bg-st-ongoing' },
    { key: 'completed', label: 'Done', value: c.completed ?? 0, edge: 'bg-st-completed' },
    { key: 'look', label: 'Needs a look', value: needsLook, edge: 'bg-st-incomplete' },
  ];
}

/** Bar widths for each technician's booked minutes, the busiest being 100%. A booked
 *  technician always shows a sliver; an idle one shows none. */
export function loadWidths(minutes: number[]): number[] {
  const most = Math.max(0, ...minutes);
  return minutes.map((m) => (m <= 0 || most <= 0 ? 0 : Math.max(3, Math.round((m / most) * 100))));
}

/** 135 -> "2 h 15 min", 60 -> "1 h", 45 -> "45 min", 0 -> "0 min". */
export const hoursText = durationText;

/** "2026-11-02" plus 6 days is "2026-11-08" (calendar days; no clock or zone involved). */
export function addDays(date: string, days: number): string {
  const d = new Date(`${date}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}
