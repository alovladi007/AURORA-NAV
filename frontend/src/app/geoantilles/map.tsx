'use client';
import { useState, useRef, useId } from 'react';
import { Minus, Plus, Maximize2 } from 'lucide-react';
import { BASE, Layer, Location, Station, Track, position, Grid, Values } from './data';
import s from './ocean.module.css';

type Props = {
  center: Location;
  extent?: number;
  layer?: Layer;
  stations?: Station[];
  stationId?: string;
  select?: (p: Location) => void;
  inspect?: (station: Station) => void;
  track?: Track;
  step?: number;
  endpoint?: Location;
  field?: Grid;
  anomalies?: { points: (Location & { anomaly: number })[]; span: number };
  variable?: keyof Pick<Values, 'temperature_c' | 'salinity' | 'sound_speed_m_s'>;
};
const labels: [string, number, number][] = [
  ['CUBA', 21.85, -79.4],
  ['HAITI', 19.55, -72.52],
  ['DOM. REP.', 18.85, -70.1],
  ['JAMAICA', 17.37, -77.4],
  ['PUERTO RICO', 17.35, -66.4],
  ['BAHAMAS', 24.9, -76.6],
  ['YUCATÁN', 19.5, -88.5],
  ['VENEZUELA', 8.5, -65.6],
  ['COLOMBIA', 8, -74.6],
  ['BARBADOS', 12.55, -58.65],
  ['MARTINIQUE', 14.58, -59.45],
  ['FLORIDA', 27.2, -81.5],
  ['Caribbean Sea', 13.5, -73.5],
  ['North Atlantic', 24.45, -65.1],
];
const CANVAS = 900,
  HEIGHT = 520;
const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));
function bounds(center: Location, width: number) {
  const span = (width * HEIGHT) / CANVAS;
  return {
    west: clamp(center.lon - width / 2, -90, -45 - width),
    north: clamp(center.lat + span / 2, span, 30),
    scale: CANVAS / width,
  };
}
// A perceptually ordered scale. The swatch uses the same four anchors.
const fieldScale = [
  [50, 49, 115],
  [28, 121, 145],
  [85, 189, 139],
  [253, 230, 104],
];
function fieldColor(ratio: number) {
  const p = ratio * (fieldScale.length - 1);
  const i = Math.min(fieldScale.length - 2, Math.floor(p));
  return (
    'rgb(' +
    fieldScale[i].map((v, k) => Math.round(v + (p - i) * (fieldScale[i + 1][k] - v))).join(',') +
    ')'
  );
}
export function OceanMap({
  center,
  extent = 31,
  layer = 'mean',
  select,
  inspect,
  stations = [],
  stationId,
  endpoint,
  track,
  step,
  field,
  anomalies,
  variable = 'temperature_c',
}: Props) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<Location | null>(null);
  const [hover, setHover] = useState<Location | null>(null);
  const [failed, setFailed] = useState(false);
  const drag = useRef<{ x: number; y: number; lat: number; lon: number; moved: boolean } | null>(
    null,
  );
  const id = 'cross' + useId().replace(/[^a-z0-9]/gi, '');
  const width = Math.min(45, extent / zoom);
  const { west, north, scale } = bounds(pan || center, width);
  const x = (lon: number) => (lon - west) * scale;
  const y = (lat: number) => (north - lat) * scale;
  const interval = width > 22 ? 5 : width > 12 ? 2 : 1;
  const meridians = Array.from({ length: 46 }, (_, i) => -90 + i).filter((v) => v % interval === 0);
  const parallels = Array.from({ length: 31 }, (_, i) => i).filter((v) => v % interval === 0);
  const pointer = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    return {
      lon: +(west + ((e.clientX - rect.left) / rect.width) * width).toFixed(4),
      lat: +(north - (((e.clientY - rect.top) / rect.height) * HEIGHT) / scale).toFixed(4),
    };
  };
  const chosen = step == null ? undefined : track?.track[step];
  const coords = track?.track.map((p) => x(p.lon) + ',' + y(p.lat)) || [];
  const values = field?.points.map((p) => p[variable]).filter((v): v is number => v !== null) ?? [];
  const min = Math.min(...values),
    max = Math.max(...values);
  return (
    <div className={s.map}>
      <svg
        className={s.raster}
        viewBox="0 0 900 520"
        aria-label="Caribbean relief map. Use the location controls to select by keyboard."
        role="group"
        onPointerDown={(e) => {
          if (!e.isPrimary || e.button !== 0) return;
          const p = pointer(e);
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX, y: e.clientY, lat: p.lat, lon: p.lon, moved: false };
        }}
        onPointerMove={(e) => {
          const p = pointer(e);
          setHover(p);
          const d = drag.current;
          if (!d || !e.isPrimary || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
          if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 4) d.moved = true;
          if (d.moved)
            setPan({
              lat: north - HEIGHT / (2 * scale) + d.lat - p.lat,
              lon: west + width / 2 + d.lon - p.lon,
            });
        }}
        onPointerLeave={() => setHover(null)}
        onPointerCancel={() => {
          drag.current = null;
        }}
        onPointerUp={(e) => {
          if (!e.isPrimary) return;
          const d = drag.current;
          drag.current = null;
          if (d && !d.moved) select?.(pointer(e));
        }}
      >
        <defs>
          <g id={id} stroke="white" fill="none" strokeWidth="1.7">
            <circle r="15" stroke="#133346" strokeWidth="3" />
            <circle r="15" />
            <circle r="5" fill="#ee6732" />
            <path d="M-23 0H-10 M23 0H10 M0 23V10 M0 -23V-10" />
          </g>
        </defs>
        <image
          href={BASE + 'relief/map.png?layer=' + layer}
          x={x(-90)}
          y={y(30)}
          width={45 * scale}
          height={30 * scale}
          preserveAspectRatio="none"
          onError={() => setFailed(true)}
          onLoad={() => setFailed(false)}
        />
        {anomalies && (
          <g opacity=".78" shapeRendering="crispEdges">
            {anomalies.points.map((p) => {
              const ratio = clamp(p.anomaly / anomalies.span, -1, 1);
              const endpoint = ratio < 0 ? [20, 91, 159] : [193, 60, 23];
              const rgb = [248, 247, 235].map((v, i) =>
                Math.round(v + Math.abs(ratio) * (endpoint[i] - v)),
              );
              return (
                <rect
                  key={p.lat + ',' + p.lon}
                  x={x(p.lon - 1.25)}
                  y={y(p.lat + 1.25)}
                  width={scale * 2.5}
                  height={scale * 2.5}
                  fill={'rgb(' + rgb.join(',') + ')'}
                />
              );
            })}
          </g>
        )}
        {field && (
          <g opacity=".78">
            {field.points.map((p) => {
              const value = p[variable];
              if (value === null) return null;
              const ratio = clamp((value - min) / (max - min || 1), 0, 1);
              return (
                <rect
                  key={p.lat + ',' + p.lon}
                  x={x(p.lon - 0.5)}
                  y={y(p.lat + 0.5)}
                  width={scale}
                  height={scale}
                  fill={fieldColor(ratio)}
                />
              );
            })}
          </g>
        )}
        <g stroke="white" opacity=".24" strokeDasharray="3 5">
          {meridians.map((m) => (
            <path key={m} d={'M' + x(m) + ' 0V520'} />
          ))}
          {parallels.map((p) => (
            <path key={p} d={'M0 ' + y(p) + 'H900'} />
          ))}
        </g>
        <g className={s.ticks}>
          {meridians
            .filter((m) => x(m) > 50 && x(m) < 832)
            .map((m) => (
              <text key={m} x={x(m)} y={21} textAnchor="middle">
                {-m}°W
              </text>
            ))}
          {parallels
            .filter((p) => y(p) > 30 && y(p) < 470)
            .map((p) => (
              <text key={p} x={12} y={y(p) - 4}>
                {p}°N
              </text>
            ))}
        </g>
        <g className={s.mapLabels}>
          {labels
            .filter(([name, lat, lon]) => {
              if (width >= 35 && ['DOM. REP.', 'MARTINIQUE'].includes(name)) return false;
              const half = name.length * (name === name.toUpperCase() ? 7 : 9);
              if (
                x(lon) < half + 8 ||
                x(lon) > CANVAS - half - 8 ||
                y(lat) < 46 ||
                y(lat) > HEIGHT - 36
              )
                return false;
              if (y(lat) < 184 && x(lon) + half > 808) return false;
              return !stations.some(
                (st) =>
                  Math.abs(y(st.lat) - y(lat) + 5) < 20 && Math.abs(x(lon) - x(st.lon)) < half + 12,
              );
            })
            .map(([name, lat, lon]) => (
              <text
                key={name}
                x={x(lon)}
                y={y(lat)}
                textAnchor="middle"
                className={name === name.toUpperCase() ? '' : s.sea}
              >
                {name}
              </text>
            ))}
        </g>
        {track && (
          <g fill="none" strokeLinejoin="round">
            <polyline points={coords.join(' ')} stroke="#243540" strokeWidth="5" />
            <polyline
              points={coords.join(' ')}
              stroke="#fff4c3"
              strokeWidth="3"
              strokeDasharray="6 3"
            />
            <polyline
              points={coords.slice(0, (step ?? 0) + 1).join(' ')}
              stroke="#ff7b42"
              strokeWidth="4"
            />
            {track.track.map((p, i) =>
              p.event === 'L' ? (
                <rect
                  key={i}
                  x={x(p.lon) - 4}
                  y={y(p.lat) - 4}
                  width="8"
                  height="8"
                  fill="#fff"
                  stroke="#a24012"
                />
              ) : null,
            )}
          </g>
        )}
        {endpoint && (
          <g>
            <line
              x1={x(center.lon)}
              y1={y(center.lat)}
              x2={x(endpoint.lon)}
              y2={y(endpoint.lat)}
              stroke="#ffe693"
              strokeWidth="3"
            />
            <use href={'#' + id} x={x(endpoint.lon)} y={y(endpoint.lat)} />
          </g>
        )}
        <use href={'#' + id} x={x(center.lon)} y={y(center.lat)} />
        {stations.map((st) => {
          const active = st.id === stationId;
          if (x(st.lon) < 0 || x(st.lon) > 900 || y(st.lat) < 0 || y(st.lat) > 520) return null;
          return (
            <g
              key={st.id}
              className={s.station}
              role="button"
              tabIndex={0}
              aria-label={'Buoy ' + st.id + ' ' + st.name}
              transform={'translate(' + x(st.lon) + ' ' + y(st.lat) + ')'}
              onPointerDown={(e) => e.stopPropagation()}
              onClick={() => inspect?.(st)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  inspect?.(st);
                }
              }}
            >
              <title>{st.id + ' · ' + st.name}</title>
              <circle r={active ? 14 : 10} fill="#092f42" stroke="white" strokeWidth="1.5" />
              <circle r={active ? 8 : 5} fill={active ? '#ff9554' : '#70e6cb'} />
              <text x="15" y={-7}>
                {st.id}
              </text>
            </g>
          );
        })}
        {chosen && (
          <g transform={'translate(' + x(chosen.lon) + ' ' + y(chosen.lat) + ')'}>
            <circle r="17" stroke="#fff" strokeWidth="2" fill="#bc4719" />
            <path
              d="M-8 11Q-14 -1 -4 -6T7 -13M8 -11Q14 1 4 6T-7 13"
              fill="none"
              stroke="white"
              strokeWidth="3"
            />
            <circle r="3" fill="white" />
          </g>
        )}
      </svg>
      <div className={s.mapTools}>
        <button
          aria-label="Zoom in"
          disabled={zoom >= 4}
          onClick={() => setZoom((z) => Math.min(4, z * 1.5))}
        >
          <Plus size={17} />
        </button>
        <button
          aria-label="Zoom out"
          disabled={width >= 45}
          onClick={() => setZoom((z) => z / 1.5)}
        >
          <Minus size={17} />
        </button>
        <button
          aria-label="Reset map"
          onClick={() => {
            setPan(null);
            setZoom(1);
          }}
        >
          <Maximize2 size={15} />
        </button>
      </div>
      <div className={s.readout}>{position(hover || center)}</div>
      {failed && <span className={s.mapError}>Relief image unavailable</span>}
      {!!values.length && (
        <span className={s.fieldKey}>
          {min.toFixed(1)}{' '}
          <i
            style={{
              background:
                'linear-gradient(to right,' +
                fieldScale.map((x) => 'rgb(' + x.join(',') + ')').join(',') +
                ')',
            }}
          />{' '}
          {max.toFixed(1)}
        </span>
      )}
    </div>
  );
}
