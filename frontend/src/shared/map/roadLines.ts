// Asking the server for the roads between stops, once per distinct line. Plain
// functions (no React) so they are tested without a browser; RoadPolyline.tsx uses them.
import { fetchRoadLine } from '../api/client';

export type Point = [lat: number, lng: number];

const MAX_POINTS = 25; // the server's limit for one line
const answers = new Map<string, Promise<Point[] | null>>();

export const lineKey = (points: Point[]) =>
  points.map(([a, b]) => `${a.toFixed(5)},${b.toFixed(5)}`).join('|');

/**
 * The road-following line for these stops, or null to keep the straight one (no road
 * service, too few or too many stops, or any failure). A failure is not remembered, so
 * a later look can try again; a good answer is remembered for the page's life.
 */
export function roadLine(points: Point[]): Promise<Point[] | null> {
  if (points.length < 2 || points.length > MAX_POINTS) return Promise.resolve(null);
  const key = lineKey(points);
  const known = answers.get(key);
  if (known) return known;
  const asked = fetchRoadLine(points)
    .then((line) => {
      if (line === null) answers.delete(key); // maybe off, maybe a hiccup: ask again next time
      return line;
    })
    .catch(() => {
      answers.delete(key);
      return null;
    });
  answers.set(key, asked);
  return asked;
}

/** Forget what was learned (tests, and a page that wants a fresh look). */
export const forgetRoadLines = () => answers.clear();
