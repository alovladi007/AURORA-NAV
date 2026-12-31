'use client';
import { StormPressure } from './atmosphere';

import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Download,
  Pause,
  Play,
  RotateCcw,
  Search,
} from 'lucide-react';
import { Locations, type Workspace } from './atlas';
import { Chart, Loading, Metric, ORANGE, Source } from './chart';
import {
  BASE,
  DEFAULT,
  MONTHS,
  count,
  position,
  queryPoint,
  show,
  useOcean,
  type Fix,
  type Location,
  type Station,
  type StormIndex,
  type Track,
} from './data';
import { OceanMap } from './map';
import s from './ocean.module.css';
import style from './storms.module.css';

const MATTHEW = 'AL142016';
const YEARS = Array.from({ length: 2025 - 1851 + 1 }, (_, i) => 2025 - i);
const PAGE_SIZE = 6;
const initial = { start: 1851, end: 2025, radius: 600, order: 'nearest' };
const status: Record<string, string> = {
  TD: 'Tropical depression',
  TS: 'Tropical storm',
  HU: 'Hurricane',
  SD: 'Subtropical depression',
  SS: 'Subtropical storm',
  EX: 'Extratropical cyclone',
  LO: 'Low pressure system',
  WV: 'Tropical wave',
  DB: 'Disturbance',
};
const events: Record<string, string> = {
  C: 'Coastal approach',
  G: 'Genesis',
  I: 'Intensity peak',
  L: 'Landfall',
  P: 'Pressure minimum',
  R: 'Rapid intensity change',
  S: 'Status change',
  T: 'Additional position',
  W: 'Wind maximum',
};

function day(time: string) {
  return Number(time.slice(8, 10)) + ' ' + MONTHS[Number(time.slice(5, 7))].slice(0, 3);
}

function stamp(time: string) {
  return day(time) + ' ' + time.slice(0, 4) + ' · ' + time.slice(11, 16) + ' UTC';
}

// Use the same spherical distance as /storms. Catalog points describe the latest
// archived station locations, which can differ from earlier deployments.
function distance(from: Location, to: Location) {
  const radians = Math.PI / 180;
  const a =
    Math.sin(((to.lat - from.lat) * radians) / 2) ** 2 +
    Math.cos(from.lat * radians) *
      Math.cos(to.lat * radians) *
      Math.sin(((to.lon - from.lon) * radians) / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.sqrt(Math.min(1, a)));
}

export function StormPanel(props: Workspace) {
  const [filters, setFilters] = useState(() =>
    props.stormId ? { ...initial, radius: 20000 } : initial,
  );
  const [revision, refresh] = useState(0);
  const [name, setName] = useState(props.stormId || '');
  const [query, setQuery] = useState(props.stormId || '');
  const { start, end, radius, order } = filters;

  useEffect(() => {
    const timeout = window.setTimeout(() => setQuery(name.trim()), 300);
    return () => window.clearTimeout(timeout);
  }, [name]);

  function reset(sample: boolean) {
    if (sample) props.move(DEFAULT);
    setName(sample ? MATTHEW : '');
    setQuery(sample ? MATTHEW : '');
    setFilters(initial);
    refresh((n) => n + 1);
  }

  const params = new URLSearchParams({
    start: String(start),
    end: String(end),
    radius_km: String(radius),
    q: query,
    order,
    limit: String(PAGE_SIZE),
  });
  const key = queryPoint(props.location) + '&' + params.toString();

  return (
    <>
      <form
        className={s.filterBar + ' ' + style.filters}
        role="search"
        aria-label="Atlantic storm archive"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(name.trim());
        }}
      >
        <label className={s.wide}>
          Storm name or ID
          <span className={style.search}>
            <Search size={15} aria-hidden="true" />
            <input
              type="search"
              maxLength={40}
              autoComplete="off"
              placeholder="Matthew or AL142016"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </span>
        </label>
        <label>
          From
          <select
            value={start}
            onChange={(e) => {
              const value = Number(e.target.value);
              setFilters({ ...filters, start: value, end: Math.max(end, value) });
            }}
          >
            {YEARS.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          To
          <select
            value={end}
            onChange={(e) => {
              const value = Number(e.target.value);
              setFilters({ ...filters, start: Math.min(start, value), end: value });
            }}
          >
            {YEARS.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Search radius
          <select
            value={radius}
            onChange={(e) => setFilters({ ...filters, radius: Number(e.target.value) })}
          >
            {[50, 100, 250, 600, 1000, 2000, 5000, 20000].map((km) => (
              <option key={km} value={km}>
                {count(km)} km
              </option>
            ))}
          </select>
        </label>
        <label>
          Sort by
          <select value={order} onChange={(e) => setFilters({ ...filters, order: e.target.value })}>
            <option value="nearest">Nearest fix</option>
            <option value="recent">Most recent</option>
            <option value="wind">Peak wind</option>
          </select>
        </label>
        <button
          type="button"
          className={s.square}
          title="Reset filters"
          aria-label="Reset storm filters"
          onClick={() => reset(false)}
        >
          <RotateCcw size={16} />
        </button>
      </form>
      <Results
        key={revision + ':' + key}
        {...props}
        params={key}
        radius={radius}
        sample={() => reset(true)}
        preferMatthew={order === 'nearest' && queryPoint(props.location) === queryPoint(DEFAULT)}
      />
    </>
  );
}

type ResultsProps = Workspace & {
  params: string;
  radius: number;
  sample: () => void;
  preferMatthew: boolean;
};

function Results(props: ResultsProps) {
  const { location, params, radius, sample, preferMatthew } = props;
  const [offset, setOffset] = useState(0);
  const [selection, setSelection] = useState('');
  const panel = useRef<HTMLDivElement>(null);
  const list = useOcean<StormIndex>('storms?' + params + '&offset=' + offset);
  const results = list.data?.results || [];
  const current =
    results.find((t) => t.id === selection) ??
    (preferMatthew && offset === 0 ? results.find((t) => t.id === MATTHEW) : undefined) ??
    results[0];
  const detail = useOcean<Track>(
    current ? 'storms/' + current.id + '?' + queryPoint(location) : null,
  );
  const data = list.data;
  const remember = props.rememberStorm;
  useEffect(() => {
    if (data) remember?.(current?.id ?? null);
  }, [data, current?.id, remember]);

  function page(next: number) {
    setSelection('');
    setOffset(next);
  }

  function choose(id: string) {
    setSelection(id);
    if (window.innerWidth <= 810) {
      panel.current?.scrollIntoView?.({ block: 'start' });
    }
  }

  const sidebar = (
    <aside className={s.card}>
      <div className={s.pad}>
        <Locations {...props} />
        <div className={s.divider} />
        <div className={style.paging}>
          <div className={s.kicker} role="status">
            {data
              ? data.total
                ? offset +
                  1 +
                  '–' +
                  (offset + results.length) +
                  ' of ' +
                  count(data.total) +
                  ' storms'
                : 'No matches'
              : 'Storm catalog'}
          </div>
          <div className={style.actions}>
            <button
              className={s.square}
              disabled={!data || offset === 0}
              aria-label="Previous storm results"
              onClick={() => page(offset - PAGE_SIZE)}
            >
              <ChevronLeft size={15} />
            </button>
            <button
              className={s.square}
              disabled={!data || offset + PAGE_SIZE >= data.total}
              aria-label="Next storm results"
              onClick={() => page(offset + PAGE_SIZE)}
            >
              <ChevronRight size={15} />
            </button>
          </div>
        </div>
        {results.length > 0 && (
          <div className={style.table}>
            <div className={style.columns}>
              <span>Storm</span>
              <span>Peak</span>
              <span>Closest</span>
            </div>
            {results.map((item) => (
              <button
                key={item.id}
                className={style.result}
                aria-pressed={current?.id === item.id}
                onClick={() => choose(item.id)}
              >
                <span>
                  <b>
                    {item.name} · {item.year}
                  </b>
                  <small>{item.id}</small>
                </span>
                <span>{show(item.max_wind_kt, 0, ' kt')}</span>
                <span>{show(item.distance_km, 1, ' km')}</span>
              </button>
            ))}
          </div>
        )}
        <p className={s.note}>
          Within {count(radius)} km of {position(location)}. Peak winds cover each entire track.
          Click the map to change the study point.
        </p>
        <button className={s.link} onClick={sample}>
          Matthew · Haiti, 2016 <ArrowRight size={14} />
        </button>
      </div>
    </aside>
  );

  return (
    <>
      <div className={style.main} ref={panel}>
        {detail.data && current ? (
          <Replay key={detail.data.id} {...props} storm={detail.data} sidebar={sidebar} />
        ) : (
          <div className={s.split}>
            {!data ? (
              <Loading error={list.isError} retry={list.refetch} />
            ) : current ? (
              <Loading error={detail.isError} retry={detail.refetch} />
            ) : (
              <div className={s.card}>
                <div className={s.pad}>
                  <h3>No matching tracks</h3>
                  <p className={s.note}>
                    Try a wider radius or a longer year range. Only recorded positions count toward
                    the radius.
                  </p>
                  <button className={s.link} onClick={sample}>
                    Open Matthew near Haiti in 2016 <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            )}
            {sidebar}
          </div>
        )}
      </div>
      {data && (
        <div className={s.footnote}>
          <span>
            {count(data.storms)} Atlantic storms · {count(data.fixes)} fixes · 1851–2025
          </span>
          <Source url={data.source_url}>NHC HURDAT2 archive</Source>
          <Source url="https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atlantic.pdf">
            Record definitions
          </Source>
        </div>
      )}
    </>
  );
}

type ReplayProps = Workspace & { storm: Track; radius: number; sidebar: React.ReactNode };

function Replay({ storm, radius, sidebar, location, move, catalog, listen }: ReplayProps) {
  const { track, nearest_index: nearest } = storm;
  const [step, setStep] = useState(nearest);
  const [playing, setPlaying] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [chartVersion, resetChart] = useState(0);
  const last = track.length - 1;
  const fix = track[step];
  const month = Number(fix.time.slice(5, 7));
  const year = Number(fix.time.slice(0, 4));
  const outside = fix.lat < 0 || fix.lat > 30 || fix.lon < -90 || fix.lon > -45;
  const nearby = (catalog?.stations || [])
    .filter((st) => st.years.includes(year) && st.wave_months[year]?.includes(month))
    .map((st) => ({ st, km: distance(fix, st) }))
    .filter(({ km }) => km <= radius)
    .sort((a, b) => a.km - b.km);
  const peak = track.findIndex((p) => p.wind_kt !== null && p.wind_kt === storm.max_wind_kt);
  const singleDay = storm.first.slice(0, 10) === storm.last.slice(0, 10);

  useEffect(() => {
    if (!playing || step >= last) return;
    const timer = window.setTimeout(() => {
      setStep(step + 1);
      if (step + 1 === last) setPlaying(false);
    }, 850);
    return () => window.clearTimeout(timer);
  }, [playing, step, last]);

  function seek(i: number, fromChart = false) {
    // A prior inspection on the chart's own slider overrides its focus prop.
    if (!fromChart) resetChart((v) => v + 1);
    setPlaying(false);
    setStep(i);
  }
  function toggle() {
    if (step === last) setStep(0);
    setPlaying(!playing);
  }
  function inspect(station: Station) {
    setPlaying(false);
    listen(station, year, month);
  }
  function chartLabel(p: Fix) {
    const hour = p.time.slice(11, 16);
    return singleDay ? hour + ' · ' + day(p.time) + ' UTC' : day(p.time) + ' · ' + hour + ' UTC';
  }

  return (
    <>
      <div className={s.split}>
        <article className={s.card}>
          <div className={s.toolbar}>
            <div className={style.identity}>
              <h3>
                {storm.name} · {storm.year}
              </h3>
              <span>{storm.id}</span>
            </div>
            <a
              className={s.link + ' ' + style.download}
              href={BASE + 'storms/' + storm.id + '/export.csv'}
            >
              <Download size={15} />
              Track CSV
            </a>
          </div>
          <OceanMap
            extent={40}
            center={location}
            select={move}
            track={storm}
            step={step}
            stations={nearby.map(({ st }) => st)}
            inspect={inspect}
          />
          <div className={s.pad}>
            <div className={style.frame}>
              <time dateTime={fix.time}>{stamp(fix.time)}</time>
              <div className={style.badges}>
                <strong>{status[fix.status] || fix.status}</strong>
                {fix.event && <span>{events[fix.event] || fix.event}</span>}
              </div>
            </div>
            <div className={style.player}>
              <div className={style.actions}>
                <button
                  className={s.square}
                  disabled={step === 0}
                  aria-label="Previous fix"
                  onClick={() => seek(step - 1)}
                >
                  <ChevronLeft size={16} />
                </button>
                <button
                  className={style.play}
                  aria-label={playing ? 'Pause track' : 'Play track'}
                  disabled={last === 0}
                  onClick={toggle}
                >
                  {playing ? (
                    <Pause size={15} fill="currentColor" />
                  ) : (
                    <Play size={15} fill="currentColor" />
                  )}
                </button>
                <button
                  className={s.square}
                  disabled={step === last}
                  aria-label="Next fix"
                  onClick={() => seek(step + 1)}
                >
                  <ChevronRight size={16} />
                </button>
              </div>
              <input
                type="range"
                aria-label="Best track fix"
                aria-valuetext={stamp(fix.time)}
                min={0}
                max={last}
                value={step}
                disabled={!last}
                onChange={(e) => seek(+e.target.value)}
              />
              <span>
                {step + 1} / {track.length}
              </span>
            </div>
            <div className={s.four}>
              <Metric name="Sustained wind" value={show(fix.wind_kt, 0, ' kt')} />
              <Metric name="Pressure" value={show(fix.pressure_hpa, 0, ' hPa')} />
              <Metric name="From study point" value={show(fix.distance_km, 1, ' km')} />
              <Metric
                name="Center"
                value={<span className={style.position}>{position(fix)}</span>}
              />
            </div>
            <div className={style.jumps}>
              <button className={s.link} onClick={() => seek(nearest)}>
                <Crosshair size={15} />
                Closest fix · {show(track[nearest].distance_km, 1, ' km')}
              </button>
              <select
                value=""
                aria-label="Jump to recorded event"
                onChange={(e) => seek(+e.target.value)}
              >
                <option value="" disabled>
                  Jump to event
                </option>
                <option value={0}>Start · {stamp(storm.first)}</option>
                {peak >= 0 && (
                  <option value={peak}>Peak wind · {show(storm.max_wind_kt, 0, ' kt')}</option>
                )}
                {track.map(
                  (p, i) =>
                    p.event && (
                      <option key={i} value={i}>
                        {events[p.event] || p.event} · {stamp(p.time)}
                      </option>
                    ),
                )}
                <option value={last}>End · {stamp(storm.last)}</option>
              </select>
            </div>
            <p className={s.note}>
              {outside && <b>This position is outside the regional map. </b>}
              The orange path shows the replay through this fix. White squares mark recorded
              landfalls.
            </p>
          </div>
        </article>
        {sidebar}
      </div>
      <div className={s.split}>
        <article className={s.card}>
          <div className={s.pad}>
            <div className={s.kicker}>
              Track history · {day(storm.first)} {storm.first.slice(0, 4)} to {day(storm.last)}{' '}
              {storm.last.slice(0, 4)}
            </div>
            <Chart
              key={playing ? 'playing' : chartVersion}
              title="Maximum sustained wind"
              unit="kt"
              fromZero
              digits={0}
              focus={step}
              onSelect={(i) => seek(i, true)}
              labels={track.map(chartLabel)}
              xs={track.map((p) => Date.parse(p.time))}
              lines={[{ name: 'Wind', values: track.map((p) => p.wind_kt), color: ORANGE }]}
            />
            <p className={s.note}>
              Select a point on the chart to move the replay. Each frame advances one recorded fix.
              The chart uses elapsed time, so irregular intervals keep their spacing. Wind refers to
              the storm’s maximum sustained speed.
            </p>
            <StormPressure id={storm.id} focus={step} jump={(i) => seek(i, true)} />
          </div>
        </article>
        <aside className={s.card}>
          <div className={s.pad}>
            <div className={s.kicker}>
              Buoy observations · {MONTHS[month]} {year}
            </div>
            <h3>Near the storm center</h3>
            {!catalog ? (
              <p className={s.note}>Buoy archive unavailable.</p>
            ) : nearby.length === 0 ? (
              <p className={s.note}>
                No stations within {count(radius)} km have wave records for this month. Try another
                fix or a larger radius.
              </p>
            ) : (
              <>
                <div className={style.buoys}>
                  {nearby.slice(0, expanded ? nearby.length : 4).map(({ st, km }) => (
                    <button key={st.id} onClick={() => inspect(st)}>
                      <span>
                        <b>{st.id}</b>
                        <small>{st.name.split(' - ')[0]}</small>
                      </span>
                      <span>{show(km, 0, ' km')}</span>
                      <ArrowRight size={14} />
                    </button>
                  ))}
                </div>
                {nearby.length > 4 && (
                  <button className={s.link} onClick={() => setExpanded(!expanded)}>
                    {expanded ? 'Show fewer' : 'All ' + nearby.length + ' stations'}
                  </button>
                )}
                <p className={s.note}>
                  Open a station for the selected month. Distances use the last archived station
                  coordinates. Monthly coverage may leave gaps at the time of the fix.
                </p>
              </>
            )}
          </div>
        </aside>
      </div>
    </>
  );
}
