import { useEffect, useState } from 'react';
import { Polyline } from 'react-leaflet';
import { lineKey, roadLine, type Point } from './roadLines';

interface Props {
  positions: Point[];
  color: string;
  /** Line width in pixels; a road line is one pixel wider than a straight one. */
  weight?: number;
  opacity?: number;
}

/**
 * A technician's route, always a solid line. It starts as the straight line between stops
 * (an estimate) and, if the server has a road service, follows the roads instead. If there
 * is none, or it fails, the straight line simply stays.
 */
export default function RoadPolyline({ positions, color, weight, opacity = 0.85 }: Props) {
  const key = lineKey(positions);
  const [road, setRoad] = useState<{ key: string; line: Point[] } | null>(null);

  useEffect(() => {
    let current = true;
    void roadLine(positions).then((line) => {
      if (current && line) setRoad({ key, line });
    });
    return () => {
      current = false;
    };
    // `key` stands for the positions: a new array with the same points must not ask again
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const onRoad = road?.key === key;
  return (
    <Polyline
      positions={onRoad ? road.line : positions}
      pathOptions={{ color, weight: (weight ?? 3) + (onRoad ? 1 : 0), opacity }}
    />
  );
}
