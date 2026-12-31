'use client';
import { useState } from 'react';
import { Download } from 'lucide-react';
import { Locations, Workspace } from './atlas';
import { OceanMap } from './map';
import { BLUE, Chart, GREEN, GRAY, Loading, Metric, ORANGE, Source } from './chart';
import { Outlook } from './outlook';
import { BASE, count, Location, MONTHS, position, queryPoint, show, useOcean } from './data';
import s from './ocean.module.css';

type Key = 'slp' | 'air';
type Catalog = {
  first: number;
  last: number;
  years: number[];
  cells: number;
  notice: string;
  source_url: string;
  sites: [string, number, number][];
  variables: Record<Key, { name: string; unit: string }>;
};
type Row = {
  year: number;
  mean: number | null;
  min: number | null;
  max: number | null;
  anomaly: number | null;
  sd: number | null;
  global_anomaly: number | null;
  belt_anomaly: number | null;
  times: number | null;
};
type Series = Location & { distance_km: number; normal_1991_2020: number; series: Row[] };
type Grid = {
  points: (Location & { mean: number; anomaly: number })[];
};
type Synoptic = {
  series: { time: string; slp_hpa: number; air_sigma995_c: number }[];
  sources: { field: Key; year: number; source_url: string }[];
};
const titles: Record<Key, string> = { slp: 'Pressure', air: 'Air temperature' };
const label = (v: number | null, unit: string) => (v != null && v > 0 ? '+' : '') + show(v, 2, ' ' + unit);

export function Atmosphere(context: Workspace) {
  const { location, move, air, setAir } = context;
  const { year, month, field, site } = air;
  const monthTo = (m: number) => setAir({ ...air, month: m });
  const [mapVersion, resetMap] = useState(0);
  const [gap, setGap] = useState<number | null>(null);
  const catalog = useOcean<Catalog>('reanalysis');
  const qs = 'field=' + field + '&month=' + month;
  const historyPath = 'reanalysis/series?' + qs + '&' + queryPoint(location);
  const gridPath = 'reanalysis/grid?' + qs + '&year=' + year;
  const sitePath = 'reanalysis/synoptic?month=' + month + '&site=' + site + '&year=' + year;
  const series = useOcean<Series>(historyPath);
  const missingYear = catalog.data?.years && !catalog.data.years.includes(year);
  const grid = useOcean<Grid>(catalog.data && !missingYear ? gridPath : null);
  const sub = useOcean<Synoptic>(catalog.data && !missingYear ? sitePath : null);
  if (!catalog.data) return <Loading error={catalog.isError} retry={catalog.refetch} />;
  const c = catalog.data;
  const { unit, name } = c.variables[field];
  const years = Array.from({ length: c.last - c.first + 1 }, (_, index) => c.first + index);
  const available = c.years ?? years;
  const missing = years.filter((y) => !available.includes(y));
  const pickYear = (y: number) => {
    if (!available.includes(y)) {
      setGap(y);
      return;
    }
    setGap(null);
    setAir({ ...air, year: y });
  };
  if (missingYear) {
    return (
      <div className={s.notice} role="status">
        This archive does not include both fields for {year}. The selected date has been preserved.
        <button className={s.link} onClick={() => pickYear(available[available.length - 1])}>
          View {MONTHS[month]} {available[available.length - 1]}
        </button>
      </div>
    );
  }
  const history = series.data?.series;
  const selected = history?.[year - c.first];
  const cell = series.data;
  const date = MONTHS[month] + ' ' + year;
  const hi = grid.data?.points.reduce((a, p) => Math.max(Math.abs(p.anomaly), a), 0) ?? 1;
  const span = Math.max(Math.ceil(hi * 2) / 2, 0.5);
  const siteInfo = c.sites[site];
  const siteLabels =
    sub.data?.series.map(
      (p) =>
        String(+p.time.slice(8, 10)) +
        ' ' +
        MONTHS[month].slice(0, 3) +
        ' · ' +
        p.time.slice(11, 16) +
        ' UTC',
    ) || [];
  const download = (path: string, caption: string) => (
    <a href={BASE + path + '&format=csv'} className={s.link} download>
      <Download size={15} />
      {caption}
    </a>
  );
  return (
    <>
      {missing.length > 0 && (
        <div className={s.notice} role="status">
          <strong>{available.length} complete years in the archive. </strong>
          The following years lack one or both fields and appear as gaps in the charts.{' '}
          {missing.join(', ')}.
        </div>
      )}
      <div className={s.split}>
        <div className={s.card}>
          <div className={s.toolbar}>
            <div className={s.toggle}>
              {(['slp', 'air'] as Key[]).map((key) => (
                <button key={key} aria-pressed={field === key} onClick={() => setAir({ ...air, field: key })}>
                  {titles[key]}
                </button>
              ))}
            </div>
            <div className={s.inline}>
              <select
                aria-label="Atmospheric month"
                value={month}
                onChange={(e) => monthTo(+e.target.value)}
              >
                {MONTHS.slice(1).map((m, i) => (
                  <option key={m} value={i + 1}>
                    {m}
                  </option>
                ))}
              </select>
              <select
                aria-label="Atmospheric year"
                value={year}
                onChange={(e) => pickYear(+e.target.value)}
              >
                {[...available].reverse().map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </div>
          </div>
          <OceanMap
            key={mapVersion}
            center={location}
            select={move}
            anomalies={grid.data ? { points: grid.data.points, span } : undefined}
          />
          <div className={s.mapFooter}>
            <div className={s.colorbar}>
              <div style={{ background: 'linear-gradient(to right,#145b9f,#f8f7eb,#c13c17)' }} />
              <div>
                <span>−{span}</span>
                <span>0</span>
                <span>
                  +{span} {unit}
                </span>
              </div>
            </div>
            {grid.data && download(gridPath, 'Grid CSV')}
          </div>
          <p className={s.instructions}>
            {grid.isError
              ? 'The overlay is unavailable.'
              : grid.data
                ? name +
                  ' · ' +
                  date +
                  ' departure from the 1991–2020 same-month mean. Grid spacing 2.5°.'
                : 'Reading monthly anomalies…'}
          </p>
        </div>
        <aside className={s.card}>
          <div className={s.pad}>
            <Locations {...context} />
            <div className={s.divider} />
            {cell && selected ? (
              <>
                <div className={s.kicker}>
                  {date} · {name}
                </div>
                <h2>{show(selected.mean, 2, ' ' + unit)}</h2>
                <p className={s.note}>
                  {position(cell)} · {show(cell.distance_km, 1, ' km')} from selection
                </p>
                <div className={s.stats}>
                  <Metric
                    name="1991–2020 mean"
                    value={show(cell.normal_1991_2020, 2, ' ' + unit)}
                  />
                  <Metric name="Monthly anomaly" value={label(selected.anomaly, unit)} />
                  <Metric name="Minimum" value={show(selected.min, 2, ' ' + unit)} />
                  <Metric name="Maximum" value={show(selected.max, 2, ' ' + unit)} />
                </div>
                <p className={s.note}>
                  Based on {selected.times} analyses at six-hour intervals. The grid includes land
                  and sea. Small islands and storm cores may be unresolved.
                </p>
                {download(historyPath, 'Monthly history CSV')}
              </>
            ) : (
              <Loading error={series.isError} retry={series.refetch} />
            )}
          </div>
        </aside>
      </div>
      {history && (
        <article className={s.card} style={{ marginTop: 18 }}>
          <div className={s.pad}>
            <div className={s.kicker}>
              Monthly anomalies · {c.first}–{c.last}
            </div>
            <Chart
              key={historyPath}
              title={MONTHS[month] + ' · ' + titles[field]}
              unit={unit}
              digits={2}
              labels={years.map(String)}
              focus={year - c.first}
              onSelect={(i) => pickYear(years[i])}
              lines={[
                { name: 'Local grid', color: ORANGE, values: history.map((p) => p.anomaly) },
                {
                  name: '0°–30° N centers',
                  color: GREEN,
                  values: history.map((p) => p.belt_anomaly),
                },
                {
                  name: 'Global',
                  color: BLUE,
                  values: history.map((p) => p.global_anomaly),
                  dashed: true,
                },
              ]}
            />
            {gap !== null && (
              <p className={s.note} role="status">
                Data are missing for {gap}. The map still shows {year}.
              </p>
            )}
            <p className={s.note}>
              Each series uses its own 1991–2020 reference. The global and latitude-band means
              weight grid nodes by spherical cell area. The belt includes entire rows centered from
              0° through 30° N. Select a year to update the map.
            </p>
          </div>
        </article>
      )}

      <article className={s.card} style={{ marginTop: 18 }}>
        <div className={s.toolbar}>
          <div>
            <div className={s.kicker}>Six-hour archive · {date}</div>
            <h3>{siteInfo[0]}</h3>
          </div>
          <div className={s.filterBar}>
            <select
              aria-label="Six-hour reference node"
              value={site}
              onChange={(e) => setAir({ ...air, site: +e.target.value })}
            >
              {c.sites.map(([title], i) => (
                <option value={i} key={title}>
                  {title}
                </option>
              ))}
            </select>
            {sub.data && download(sitePath, 'Six-hour CSV')}
          </div>
        </div>
        <div className={s.pad}>
          <p className={s.note}>
            Six fixed comparison nodes retain all analysis times for each available year. This
            record uses {position({ lat: siteInfo[1], lon: siteInfo[2] })}, independently of the
            map selection.
          </p>
          <button
            className={s.link}
            onClick={() => {
              move({ lat: siteInfo[1], lon: siteInfo[2] });
              resetMap((v) => v + 1);
            }}
          >
            Locate this node on the map →
          </button>
          {sub.data ? (
            <div className={s.twins}>
              <Chart
                key={sitePath}
                title="Mean sea level pressure"
                unit="hPa"
                labels={siteLabels}
                lines={[
                  { name: 'Pressure', color: BLUE, values: sub.data.series.map((p) => p.slp_hpa) },
                ]}
              />
              <Chart
                key={'air' + sitePath}
                title="Air at sigma 0.995"
                unit="°C"
                labels={siteLabels}
                lines={[
                  {
                    name: 'Temperature',
                    color: ORANGE,
                    values: sub.data.series.map((p) => p.air_sigma995_c),
                  },
                ]}
              />
            </div>
          ) : (
            <Loading error={sub.isError} retry={sub.refetch} />
          )}
          <p className={s.note}>
            {c.notice} The import processed {count(c.cells)} field values across two variables and
            retained regional summaries and reference series.
          </p>
          <div className={s.filterBar}>
            <Source url={c.source_url}>NOAA PSL</Source>
            <Source url={BASE + 'reanalysis/sources'}>Annual files and checksums</Source>
            {sub.data?.sources.map((source) => (
              <Source key={source.field} url={source.source_url}>
                {source.year} {titles[source.field]} NetCDF
              </Source>
            ))}
          </div>
        </div>
      </article>
      <Outlook
        location={location}
        field={field}
        year={year}
        hasPreviousYear={available.includes(year - 1)}
        month={month}
        setYear={pickYear}
        setMonth={monthTo}
      />
    </>
  );
}

type Pressure = {
  matched: number;
  notice: string;
  track: {
    time: string;
    match_status: 'matched' | 'missing_year' | 'outside_period' | 'non_synoptic';
    central_pressure_hpa: number | null;
    slp_hpa: number | null;
    distance_km: number | null;
  }[];
};

function describeFix(fix: Pressure['track'][number]) {
  const year = fix.time.slice(0, 4);
  switch (fix.match_status) {
    case 'missing_year':
      return 'The archive lacks a complete pair of atmospheric fields for ' + year + '.';
    case 'outside_period':
      return 'The selected fix in ' + year + ' falls outside the 1948–2025 study period.';
    case 'non_synoptic':
      return 'The selected fix falls between six-hour analysis times.';
    case 'matched':
      return 'The selected fix is ' + show(fix.distance_km, 1, ' km') + ' from its grid node.';
  }
}

export function StormPressure({
  id,
  focus,
  jump,
}: {
  id: string;
  focus: number;
  jump: (i: number) => void;
}) {
  const q = 'reanalysis/storms/' + id;
  const data = useOcean<Pressure>(q);
  if (!data.data) return <Loading error={data.isError} retry={data.refetch} />;
  const { track, matched, notice } = data.data;
  const p = track[focus];
  return (
    <>
      <div className={s.divider} />
      {matched > 0 && (
        <Chart
          title="Pressure comparison"
          unit="hPa"
          digits={1}
          labels={track.map((t) => t.time.slice(5, 10) + ' · ' + t.time.slice(11, 16) + ' UTC')}
          xs={track.map((t) => Date.parse(t.time))}
          focus={focus}
          onSelect={jump}
          lines={[
            {
              name: 'HURDAT2 center',
              color: BLUE,
              values: track.map((p) => p.central_pressure_hpa),
            },
            {
              name: 'Reanalysis node',
              color: GRAY,
              values: track.map((p) => p.slp_hpa),
              dashed: true,
            },
          ]}
        />
      )}
      <p className={s.note}>
        {matched} of {track.length} fixes have a matching analysis.{' '}
        {p && describeFix(p)}{' '}
        {matched > 0 ? notice : 'The CSV preserves every fix and its match status.'}
      </p>
      <a className={s.link} href={BASE + q + '?format=csv'} download>
        <Download size={15} />
        Pressure comparison CSV
      </a>
    </>
  );
}
