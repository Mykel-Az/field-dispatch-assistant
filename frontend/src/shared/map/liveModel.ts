// What the live map draws, worked out from the server's answer. Pure, so it is tested
// without a browser; LiveMap.tsx only turns it into Leaflet.
import type { LiveDay, LiveStop, LiveTechnician, Technician } from '../api/models';
import { techColor, type Point } from '../../dispatcher/plan/planMapModel';

export type StopState = 'done' | 'tried' | 'ongoing' | 'next' | 'todo';

export const STATE_LABEL: Record<StopState, string> = {
  done: 'Done',
  tried: 'Could not finish',
  ongoing: 'Ongoing',
  next: 'Next',
  todo: 'Still to do',
};

/** Mix two #rrggbb colours: `amount` of `other` into `base`. */
export function mix(base: string, other: string, amount: number): string {
  const channel = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16);
  const part = (i: number) =>
    Math.round(channel(base, i) * (1 - amount) + channel(other, i) * amount)
      .toString(16)
      .padStart(2, '0');
  return `#${part(0)}${part(1)}${part(2)}`;
}
/** The travelled part of a route: the technician's colour, a little brighter. */
export const travelledColor = (color: string) => mix(color, '#ffffff', 0.15);
/** The part still to go: the same colour, darker and grayer. */
export const remainingColor = (color: string) => mix(color, '#1f2937', 0.6);

export interface LiveRoute {
  id: number;
  name: string;
  color: string;
  /** The office (if known), then each place visited, in the order visited. */
  travelled: Point[];
  /** Where the technician last was, then each stop still to go. */
  remaining: Point[];
  stops: (LiveStop & { state: StopState })[];
  position: LiveTechnician['position'];
  done: number;
}

const VISITED = new Set<string>(['done', 'tried', 'ongoing']);
const point = (p: { lat: number; lng: number }): Point => [p.lat, p.lng];

/** One route per technician; `only` keeps just that technician (null keeps all). */
export function buildLive(
  day: LiveDay,
  technicians: Technician[],
  only: number | null = null,
): LiveRoute[] {
  return day.technicians
    .filter((t) => only === null || t.id === only)
    .map((t) => {
      const stops = t.stops as LiveRoute['stops'];
      const visited = stops.filter((s) => VISITED.has(s.state)).map(point);
      const ahead = stops.filter((s) => !VISITED.has(s.state)).map(point);
      const start: Point[] = day.office ? [point(day.office)] : [];
      const travelled = visited.length > 0 ? [...start, ...visited] : [];
      const from = t.position ? [point(t.position)] : start;
      return {
        id: t.id,
        name: t.name,
        color: techColor(t.id, technicians),
        travelled: travelled.length >= 2 ? travelled : [],
        remaining: ahead.length > 0 && from.length + ahead.length >= 2 ? [...from, ...ahead] : [],
        stops,
        position: t.position,
        done: stops.filter((s) => s.state === 'done').length,
      };
    });
}
