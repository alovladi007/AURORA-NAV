'use client';
import { useEffect, useId, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { show } from './data';
import s from './ocean.module.css';

export type Line = { name: string; color: string; values: (number | null)[]; dashed?: boolean };
export const BLUE = '#136887',
  ORANGE = '#b94815',
  GRAY = '#777268',
  GREEN = '#167365';
export function Metric({
  name,
  value,
  sub,
}: {
  name: string;
  value: React.ReactNode;
  sub?: string;
}) {
  return (
    <div className={s.metric}>
      <small>{name}</small>
      <strong>{value}</strong>
      {sub && <span>{sub}</span>}
    </div>
  );
}
export function Loading({ error, retry }: { error?: boolean; retry?: () => void }) {
  return (
    <div role="status" className={s.notice}>
      {error ? 'This archive is unavailable for the selected range.' : 'Reading the local archive…'}{' '}
      {error && retry && <button onClick={retry}>Retry</button>}
    </div>
  );
}
export function Source({ url, children }: { url: string; children: React.ReactNode }) {
  return (
    <a className={s.source} href={url} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={13} aria-hidden />
    </a>
  );
}
type Options = {
  title: string;
  labels: string[];
  lines: Line[];
  unit: string;
  digits?: number;
  fromZero?: boolean;
  focus?: number;
  onSelect?: (i: number) => void;
  band?: [(number | null)[], (number | null)[]];
  compact?: boolean;
  xs?: number[];
};
export function Chart({
  title,
  labels,
  lines,
  unit,
  digits = 1,
  fromZero,
  focus,
  onSelect,
  band,
  compact,
  xs,
}: Options) {
  const [hover, setHover] = useState<number | null>(null);
  // Changing year, month, or replay position supersedes an older inspection.
  useEffect(() => setHover(null), [focus]);
  const gradient = useId().replace(/:/g, '');
  const n = labels.length;
  const values = lines
    .flatMap((l) => l.values)
    .concat(...(band || []))
    .filter((v): v is number => v != null && Number.isFinite(v));
  if (!values.length || !n)
    return (
      <div className={s.notice}>No observations for {title.toLowerCase()} in this selection.</div>
    );
  const min = Math.min(...values),
    max = Math.max(...values),
    pad = Math.max((max - min) * 0.09, 0.5 * 10 ** -digits);
  const low = fromZero ? Math.min(0, min) : min - pad,
    high = max + pad;
  const W = compact ? 424 : 684,
    H = compact ? 184 : 226,
    l = compact ? 52 : 64,
    r = 18,
    t = 14,
    b = 31;
  const x = (i: number) =>
    l +
    (W - l - r) *
      (xs && xs.length > 1 ? (xs[i] - xs[0]) / (xs[n - 1] - xs[0]) : i / Math.max(n - 1, 1));
  const y = (v: number) => t + ((H - b - t) * (high - v)) / (high - low);
  const index = Math.min(n - 1, Math.max(0, hover ?? focus ?? n - 1));
  const nearest = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const u = (((e.clientX - box.left) * W) / box.width - l) / (W - l - r);
    if (xs && n > 1) {
      const goal = xs[0] + u * (xs[n - 1] - xs[0]);
      return xs.reduce((a, v, i) => (Math.abs(v - goal) < Math.abs(xs[a] - goal) ? i : a), 0);
    }
    return Math.max(0, Math.min(n - 1, Math.round(u * (n - 1))));
  };
  const path = (a: (number | null)[]) =>
    a
      .map((v, i) =>
        v == null
          ? ''
          : (i === 0 || a[i - 1] == null ? 'M' : 'L') + x(i).toFixed(2) + ' ' + y(v).toFixed(2),
      )
      .join('');
  const shade = band
    ? band[0]
        .map((lo, i) => {
          const hi = band[1][i],
            lo2 = band[0][i + 1],
            hi2 = band[1][i + 1];
          return lo == null || hi == null || lo2 == null || hi2 == null
            ? ''
            : 'M' +
                x(i) +
                ' ' +
                y(lo) +
                'L' +
                x(i + 1) +
                ' ' +
                y(lo2) +
                'L' +
                x(i + 1) +
                ' ' +
                y(hi2) +
                'L' +
                x(i) +
                ' ' +
                y(hi) +
                'Z';
        })
        .join('')
    : '';
  const ticks = [
    ...new Set(
      Array.from({ length: compact ? 3 : 5 }, (_, i) =>
        Math.round((i * (n - 1)) / (compact ? 2 : 4)),
      ),
    ),
  ];
  return (
    <figure className={s.chart}>
      <figcaption>
        <b>{title}</b>
        <span>{labels[index]}</span>
      </figcaption>
      <svg
        viewBox={'0 0 ' + W + ' ' + H}
        role="img"
        aria-label={title + ' in ' + unit}
        onPointerMove={(e) => setHover(nearest(e))}
        onPointerLeave={() => setHover(null)}
        onPointerDown={(e) => {
          const i = nearest(e);
          setHover(i);
          onSelect?.(i);
        }}
      >
        <defs>
          <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
            <stop stopColor={lines[0].color} stopOpacity="0.18" />
            <stop offset="100%" stopColor={lines[0].color} stopOpacity="0.03" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4].map((i) => {
          const v = low + ((high - low) * i) / 4;
          return (
            <g key={i}>
              <line x1={l} x2={W - r} y1={y(v)} y2={y(v)} stroke="#e4e4e0" />
              <text x={l - 8} y={y(v) + 4} textAnchor="end">
                {v.toFixed(Math.abs(high - low) >= 100 ? 0 : Math.min(digits, 2))}
              </text>
            </g>
          );
        })}
        {ticks.map((i) => (
          <text
            key={i}
            x={x(i)}
            y={H - 7}
            textAnchor={i === n - 1 ? 'end' : i === 0 ? 'start' : 'middle'}
          >
            {labels[i].split(' · ')[0]}
          </text>
        ))}
        {shade && <path d={shade} fill={'url(#' + gradient + ')'} />}
        {lines.map((line) => (
          <g key={line.name}>
            <path
              d={path(line.values)}
              stroke={line.color}
              strokeWidth={compact ? 2 : 1.8}
              strokeDasharray={line.dashed ? '5 3' : undefined}
              strokeLinejoin="round"
              fill="none"
            />
            {line.values.map((v, i) =>
              v != null &&
              (n <= 18 ||
                i === index ||
                (line.values[i - 1] == null && line.values[i + 1] == null)) ? (
                <circle
                  key={i}
                  cx={x(i)}
                  cy={y(v)}
                  r={i === index ? 4 : 2.7}
                  fill={line.color}
                  stroke="white"
                />
              ) : null,
            )}
          </g>
        ))}
        <line
          x1={x(index)}
          x2={x(index)}
          y1={t}
          y2={H - b}
          stroke="#243443"
          strokeDasharray="3 3"
          opacity=".55"
        />
      </svg>
      <div className={s.legend}>
        {lines.map((line) => (
          <span key={line.name}>
            <i style={{ background: line.color }} />
            {line.name} <b>{show(line.values[index], digits, ' ' + unit)}</b>
          </span>
        ))}
      </div>
      <input
        aria-label={'Inspect ' + title}
        type="range"
        min={0}
        max={n - 1}
        value={index}
        onChange={(e) => {
          const i = +e.target.value;
          setHover(i);
          onSelect?.(i);
        }}
      />
    </figure>
  );
}
