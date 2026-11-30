import { useEffect, useState } from 'react';
import { Polyline } from 'react-leaflet';
import { lineKey, roadLine, type Point } from './roadLines';

interface Props {
  positions: Point[];
  color: string;
}

/**
 * A technician's route. It starts as the straight dashed line between stops (an estimate)
 * and, if the server has a road service, becomes a solid line along the roads. If there is
 * none, or it fails, the dashed line simply stays.
 */
export default function RoadPolyline({ positions, color }: Props) {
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
      pathOptions={
        onRoad
          ? { color, weight: 4, opacity: 0.85 }
          : { color, weight: 3, opacity: 0.85, dashArray: '8 8' }
      }
    />
  );
}
