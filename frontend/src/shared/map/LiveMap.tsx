import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect } from 'react';
import { MapContainer, Marker, TileLayer, Tooltip, useMap } from 'react-leaflet';
import { splitLocal } from '../jobTime';
import OfficeMarker from './OfficeMarker';
import RoadPolyline from './RoadPolyline';
import {
  remainingColor,
  STATE_LABEL,
  travelledColor,
  type LiveRoute,
  type StopState,
} from './liveModel';
import type { LatLng } from './PinMap';

const US_CENTER: [number, number] = [39.8, -98.6];

/** A stop: its shape says the state (tick, "!", ring, arrow, hollow), the colour says whose it is. */
function stopHtml(state: StopState, color: string, number: number | null) {
  const base = `box-sizing:border-box;border-radius:50%;display:flex;align-items:center;justify-content:center;
    font:700 12px system-ui,sans-serif;`;
  switch (state) {
    case 'done':
      return `<div style="${base}width:22px;height:22px;background:${color};color:#fff;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.5)">✓</div>`;
    case 'tried':
      return `<div style="${base}width:22px;height:22px;background:#fff;color:${color};border:3px solid ${color};box-shadow:0 1px 3px rgba(0,0,0,.4)">!</div>`;
    case 'ongoing':
      return `<div style="${base}width:28px;height:28px;background:#fff;border:4px solid ${color};box-shadow:0 1px 4px rgba(0,0,0,.5)"><span style="width:10px;height:10px;border-radius:50%;background:${color}"></span></div>`;
    case 'next':
      return `<div style="${base}width:26px;height:26px;background:#2a2622;color:#fff;border:3px solid ${color};box-shadow:0 1px 4px rgba(0,0,0,.5)">${number ?? ''}</div>`;
    default:
      return `<div style="${base}width:22px;height:22px;background:#fff;color:#2a2622;border:2px solid ${color};box-shadow:0 1px 3px rgba(0,0,0,.4)">${number ?? ''}</div>`;
  }
}
const stopIcon = (state: StopState, color: string, number: number | null) =>
  L.divIcon({
    className: '',
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    html: stopHtml(state, color, number),
  });

function technicianIcon(name: string, color: string, selected: boolean) {
  const initials = name
    .split(/\s+/)
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
  const size = selected ? 44 : 36;
  return L.divIcon({
    className: '',
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="width:${size}px;height:${size}px;border-radius:10px;background:${color};color:#fff;border:3px solid #fff;
      box-shadow:0 0 0 2px #2a2622,0 2px 6px rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;
      font:700 13px system-ui,sans-serif">${initials}</div>`,
  });
}

function Fit({ points, signature }: { points: [number, number][]; signature: string }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 0) return;
    map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 15 });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- refit only when who is shown changes, not on every poll
  }, [map, signature]);
  return null;
}

interface Props {
  routes: LiveRoute[];
  office: LatLng | null;
  /** The technician being looked at: the others fade. */
  selectedId: number | null;
  onSelect: (id: number) => void;
  height?: number | string;
}

export default function LiveMap({ routes, office, selectedId, onSelect, height = 560 }: Props) {
  const points: [number, number][] = [
    ...(office ? ([[office.lat, office.lng]] as [number, number][]) : []),
    ...routes.flatMap((r) => r.stops.map((s) => [s.lat, s.lng] as [number, number])),
  ];
  const signature = `${routes.map((r) => r.id).join(',')}|${office ? 1 : 0}`;
  return (
    <div className="isolate overflow-hidden rounded-xl border border-line" style={{ height }}>
      <MapContainer center={US_CENTER} zoom={4} style={{ height: '100%', width: '100%' }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Fit points={points} signature={signature} />
        {office && <OfficeMarker at={office} />}
        {routes.map((r) => {
          const faded = selectedId !== null && selectedId !== r.id;
          const opacity = faded ? 0.25 : 1;
          return (
            <span key={r.id}>
              {r.remaining.length >= 2 && (
                <RoadPolyline
                  positions={r.remaining}
                  color={remainingColor(r.color)}
                  weight={4}
                  opacity={opacity}
                />
              )}
              {r.travelled.length >= 2 && (
                <RoadPolyline
                  positions={r.travelled}
                  color={travelledColor(r.color)}
                  weight={6}
                  opacity={opacity}
                />
              )}
            </span>
          );
        })}
        {routes.flatMap((r) => {
          const faded = selectedId !== null && selectedId !== r.id;
          return r.stops.map((s, i) => (
            <Marker
              key={`${r.id}-${s.job_id}`}
              position={[s.lat, s.lng]}
              icon={stopIcon(s.state as StopState, r.color, i + 1)}
              opacity={faded ? 0.3 : 1}
              title={`${s.title}: ${STATE_LABEL[s.state as StopState]}`}
              eventHandlers={{ click: () => onSelect(r.id) }}
            >
              <Tooltip direction="top" offset={[0, -12]}>
                {r.name}: {s.title} ({STATE_LABEL[s.state as StopState]})
              </Tooltip>
            </Marker>
          ));
        })}
        {routes.map(
          (r) =>
            r.position && (
              <Marker
                key={`at-${r.id}`}
                position={[r.position.lat, r.position.lng]}
                icon={technicianIcon(r.name, r.color, selectedId === r.id)}
                zIndexOffset={1000}
                opacity={selectedId !== null && selectedId !== r.id ? 0.45 : 1}
                title={`${r.name}: ${r.position.label}`}
                eventHandlers={{ click: () => onSelect(r.id) }}
              >
                <Tooltip direction="top" offset={[0, -20]}>
                  {r.name}: {r.position.label}
                  {r.position.at ? ` at ${splitLocal(r.position.at).time}` : ''}
                </Tooltip>
              </Marker>
            ),
        )}
      </MapContainer>
    </div>
  );
}
