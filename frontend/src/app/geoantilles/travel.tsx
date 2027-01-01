'use client';

import { useState } from 'react';
import { Loading, Metric, Source } from './chart';
import { BASE, MONTHS, Profile, position, show, useOcean } from './data';
import s from './ocean.module.css';
import t from './travel.module.css';

type Interval = 'surface' | 'resolved' | 'missing_pair' | 'outside_model';
type Level = {
  depth_m: number;
  sound_speed_m_s: number | null;
  interval: Interval;
  interval_ms: number | null;
  unresolved_m: number;
  one_way_ms: number | null;
  min_time_ms: number;
  max_time_ms: number;
  effective_speed_m_s: number | null;
};
type Column = {
  lat: number;
  lon: number;
  period: string;
  month: number;
  sha256: string;
  gap_min_speed_m_s: number;
  gap_max_speed_m_s: number;
  reference_m_s: number;
  levels: Level[];
};

const intervalNames: Record<Interval, string> = {
  surface: 'Surface',
  resolved: 'Paired',
  missing_pair: 'Missing pair',
  outside_model: 'Outside model',
};

// The integral is independent of the comparison speed. Reuse the API's
// times while dragging the reference slider instead of resampling the atlas.
function compare(level: Level, speed: number) {
  const inferred = level.one_way_ms == null ? null : (speed * level.one_way_ms) / 1000;
  return {
    ...level,
    inferred,
    bias: inferred == null ? null : inferred - level.depth_m,
    low: (speed * level.min_time_ms) / 1000 - level.depth_m,
    high: (speed * level.max_time_ms) / 1000 - level.depth_m,
  };
}
type Row = ReturnType<typeof compare>;

function signed(value: number, digits = 2) {
  const rounded = Math.abs(value).toFixed(digits);
  return (Number(rounded) === 0 ? '' : value < 0 ? '−' : '+') + rounded;
}

// Round sensitivity limits outwards so display rounding does not narrow the range.
const lower = (value: number) => Math.floor(value * 100) / 100;
const upper = (value: number) => Math.ceil(value * 100) / 100;

function shift(row: Row) {
  return row.bias == null
    ? signed(lower(row.low)) + ' to ' + signed(upper(row.high)) + ' m'
    : signed(row.bias) + ' m';
}

function time(row: Row) {
  return row.one_way_ms == null
    ? show(lower(row.min_time_ms), 2) + '–' + show(upper(row.max_time_ms), 2, ' ms')
    : show(row.one_way_ms, 3, ' ms');
}

function BiasPlot({
  rows,
  index,
  select,
}: {
  rows: Row[];
  index: number;
  select: (index: number) => void;
}) {
  const selected = rows[index];
  const deepest = rows[rows.length - 1].depth_m;
  const firstGap = rows.findIndex((row) => row.bias == null);
  const exact = firstGap < 0 ? rows : rows.slice(0, firstGap);
  const bounds = firstGap < 0 ? [] : rows.slice(firstGap - 1);
  const edge = Math.max(0.001, ...rows.flatMap((row) => [Math.abs(row.low), Math.abs(row.high)]));
  const step = 10 ** Math.floor(Math.log10(edge)) / 2;
  const limit = Math.ceil((edge * 1.06) / step) * step;
  const x = (bias: number) => 50 + (50 * bias) / limit;
  const y = (row: Row) => (100 * row.depth_m) / deepest;
  const points = (values: Row[], key: 'low' | 'high') =>
    values.map((row) => x(row[key]) + ',' + y(row)).join(' ');
  const line = points(exact, 'low');
  const low = points(bounds, 'low');
  const high = points([...bounds].reverse(), 'high');
  const axis = Number(limit.toPrecision(3)).toString();

  return (
    <figure className={t.figure}>
      <figcaption>
        <b>Bias in inferred depth</b>
        <span>Depth increases downward</span>
      </figcaption>
      <div className={t.plot}>
        {[0, 25, 50, 75, 100].map((pct) => (
          <div key={pct} className={t.grid} style={{ top: pct + '%' }}>
            <span>{(deepest * pct) / 100} m</span>
          </div>
        ))}
        <div className={t.scale}>
          <span>−{axis} m</span>
          <span>0</span>
          <span>+{axis} m</span>
        </div>
        <div
          className={t.interactive}
          role="slider"
          aria-label="Select a standard depth on the bias graph"
          aria-orientation="vertical"
          aria-valuemin={rows[1].depth_m}
          aria-valuemax={deepest}
          aria-valuenow={selected.depth_m}
          aria-valuetext={selected.depth_m + ' m, bias ' + shift(selected)}
          tabIndex={0}
          onKeyDown={(e) => {
            const next = (
              {
                ArrowDown: index + 1,
                ArrowRight: index + 1,
                ArrowUp: index - 1,
                ArrowLeft: index - 1,
                Home: 1,
                End: rows.length - 1,
              } as Record<string, number>
            )[e.key];
            if (next == null) return;
            e.preventDefault();
            select(Math.min(rows.length - 1, Math.max(1, next)));
          }}
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const depth = ((e.clientY - rect.top) / rect.height) * deepest;
            const delta = (i: number) => Math.abs(rows[i].depth_m - depth);
            select(rows.reduce((best, _, i) => (i > 0 && delta(i) < delta(best) ? i : best), 1));
          }}
        >
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <line x1="50" x2="50" y1="0" y2="100" className={t.zero} />
            {exact.length > 1 && (
              <>
                <polygon points={line + ' 50,' + y(exact[exact.length - 1])} fill="#16736518" />
                <polyline points={line} className={t.curve} />
              </>
            )}
            {bounds.length > 1 && (
              <>
                <polygon points={low + ' ' + high} fill="#e79c424d" />
                <polyline points={low} className={t.bound} />
                <polyline points={high} className={t.bound} />
              </>
            )}
            <line x1="0" x2="100" y1={y(selected)} y2={y(selected)} className={t.guide} />
            {selected.bias == null && (
              <line
                x1={x(selected.low)}
                x2={x(selected.high)}
                y1={y(selected)}
                y2={y(selected)}
                className={t.range}
              />
            )}
          </svg>
          {selected.bias != null && (
            <i
              className={t.marker}
              style={{ left: x(selected.bias) + '%', top: y(selected) + '%' }}
            />
          )}
        </div>
      </div>
      <div className={t.sign}>
        <span>← Shallower</span>
        <span>Deeper →</span>
      </div>
      <p className={s.note}>
        Select a level on the curve or use the depth menu. The scale adjusts to the comparison
        speed. {firstGap >= 0 && 'Amber shows conditional bounds where the path has gaps.'}
      </p>
    </figure>
  );
}

function Experiment({ column, params }: { column: Column; params: string }) {
  const [speed, setSpeed] = useState(column.reference_m_s);
  const [index, setIndex] = useState(() => {
    const start = column.levels.findIndex((level) => level.depth_m >= 1000);
    return start < 0 ? column.levels.length - 1 : start;
  });
  const rows = column.levels.map((level) => compare(level, speed));
  const row = rows[index];
  const surface = rows[0].sound_speed_m_s;
  const peak = rows.reduce(
    (best, level) => (Math.abs(level.bias ?? 0) > Math.abs(best.bias ?? 0) ? level : best),
    rows[0],
  );
  const url =
    BASE + 'hydrography/travel?' + params + '&depth_m=' + row.depth_m + '&reference_m_s=' + speed;
  return (
    <>
      <div className={t.layout}>
        <BiasPlot rows={rows} index={index} select={setIndex} />
        <div className={t.panel}>
          <label className={s.inline}>
            Experiment depth
            <select value={index} onChange={(e) => setIndex(Number(e.target.value))}>
              {rows.map(
                (level, i) =>
                  i > 0 && (
                    <option key={level.depth_m} value={i}>
                      {level.depth_m} m{level.unresolved_m > 0 ? ' · bounds' : ''}
                    </option>
                  ),
              )}
            </select>
          </label>
          <label className={t.control}>
            <span>
              Uniform sound speed <b>{speed} m/s</b>
            </span>
            <input
              type="range"
              min={1300}
              max={1800}
              step={1}
              value={speed}
              aria-label="Uniform sound speed in metres per second"
              aria-valuetext={speed + ' m/s'}
              onChange={(e) => setSpeed(Number(e.target.value))}
            />
          </label>
          <div className={t.presets}>
            <button type="button" aria-pressed={speed === 1500} onClick={() => setSpeed(1500)}>
              1,500 m/s
            </button>
            {surface != null && (
              <button
                type="button"
                aria-pressed={speed === Math.round(surface)}
                onClick={() => setSpeed(Math.round(surface))}
              >
                Surface ≈ {Math.round(surface)} m/s
              </button>
            )}
          </div>
          <div aria-live="polite" aria-atomic="true" className={t.response}>
            <small>Bias at {row.depth_m} m</small>
            <strong>{shift(row)}</strong>
            {row.inferred == null ? (
              <span>{row.unresolved_m} m of this path lack a valid interval speed.</span>
            ) : (
              <span>The uniform model places this level at {show(row.inferred, 2, ' m')}.</span>
            )}
          </div>
          <div className={s.stats}>
            <Metric name="One-way time" value={time(row)} />
            <Metric name="Uniform time" value={show((1000 * row.depth_m) / speed, 3, ' ms')} />
            <Metric name="Effective speed" value={show(row.effective_speed_m_s, 2, ' m/s')} />
            <Metric name="Speed at depth" value={show(row.sound_speed_m_s, 2, ' m/s')} />
          </div>
          <Source url={url}>Calculation JSON</Source>
        </div>
      </div>

      {rows[rows.length - 1].unresolved_m > 0 && (
        <p className={s.notice}>
          The profile has missing pairs or values outside the speed model. Bounds assume{' '}
          {column.gap_min_speed_m_s}–{column.gap_max_speed_m_s} m/s in every unresolved interval.
          They describe sensitivity to that assumption and carry no confidence level.
        </p>
      )}
      {peak.depth_m > 0 && (
        <p className={s.note}>
          Among complete paths, the largest shift by magnitude occurs at {peak.depth_m} m, with a
          signed bias of {shift(peak)}.
        </p>
      )}
      <details className={s.details}>
        <summary>Method and layer values</summary>
        <p className={s.note}>
          The model integrates reciprocal sound speed from the surface. It linearly interpolates the
          reciprocals of adjacent valid Mackenzie speed estimates. Multiplying one-way time in
          seconds by the uniform speed gives the inferred depth. Bias is inferred depth minus the
          selected depth. The 1° climate grid cannot establish local water depth or present
          conditions.
        </p>
        <div
          className={s.tableWrap + ' ' + t.table}
          tabIndex={0}
          role="region"
          aria-label="Travel times by depth"
        >
          <table>
            <thead>
              <tr>
                <th>Depth</th>
                <th>Speed (m/s)</th>
                <th>Layer above</th>
                <th>Layer time (ms)</th>
                <th>One-way time</th>
                <th>Depth bias</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((level, i) => (
                <tr key={level.depth_m} aria-current={i === index ? 'true' : undefined}>
                  <td>{level.depth_m} m</td>
                  <td>{show(level.sound_speed_m_s, 3)}</td>
                  <td>{intervalNames[level.interval]}</td>
                  <td>{show(level.interval_ms, 3)}</td>
                  <td>{time(level)}</td>
                  <td>{shift(level)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}

export function Travel({ profile, params }: { profile: Profile; params: string }) {
  const usable = profile.levels.length > 1 && profile.levels[0].depth_m === 0;
  const query = useOcean<Column>(usable ? 'hydrography/travel?' + params : null);
  const column = query.data;
  return (
    <section className={s.card + ' ' + t.lab} aria-label="Acoustic travel-time experiment">
      <div className={s.toolbar}>
        <div>
          <div className={s.kicker}>Vertical acoustics</div>
          <h3>One-way travel time</h3>
        </div>
        <span className={t.meta}>
          {position(profile)} · {MONTHS[profile.month]} {profile.period}
        </span>
      </div>
      <div className={s.pad}>
        {!usable ? (
          <p className={s.note}>This cell needs a paired surface and at least one deeper level.</p>
        ) : !column ? (
          <Loading error={query.isError} retry={query.refetch} />
        ) : column.sha256 !== profile.sha256 ||
          column.lat !== profile.lat ||
          column.lon !== profile.lon ? (
          <p className={s.notice}>
            The archive changed during this comparison. Reload to match both profiles.
          </p>
        ) : (
          <Experiment key={params + column.sha256} column={column} params={params} />
        )}
      </div>
    </section>
  );
}
