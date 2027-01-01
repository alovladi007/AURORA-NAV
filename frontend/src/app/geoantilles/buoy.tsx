'use client';
import { WaveStudy } from './wave';
import { useState } from 'react';
import { Download } from 'lucide-react';
import { BASE, MONTHS, Observations, Station, count, show, useOcean, position } from './data';
import { BLUE, ORANGE, GRAY, GREEN, Chart, Loading, Metric, Source, Line } from './chart';
import { OceanMap } from './map';
import { Workspace } from './atlas';
import s from './ocean.module.css';

export type Selection = { id: string; year: number; month: number };
const variables = {
  wave_m: ['Significant wave height', 'm'],
  wind_ms: ['Wind speed', 'm/s'],
  sst_c: ['Sea temperature', '°C'],
  period_s: ['Dominant period', 's'],
  pressure_hpa: ['Air pressure', 'hPa'],
};
type Variable = keyof typeof variables;
type Props = Workspace & { selection: Selection; change: (next: Selection) => void };
export function BuoyPanel({ catalog, selection, change, go, move }: Props) {
  const [variable, setVariable] = useState<Variable>('wave_m');
  const [horizon, setHorizon] = useState(6);
  const { id, year, month } = selection;
  const path = 'buoys/' + id;
  const args = '?year=' + year + '&month=' + month + '&horizon=' + horizon;
  const q = useOcean<Observations>(path + args);
  const data = q.data;
  const st = catalog?.stations.find((p) => p.id === id);
  const [title, unit] = variables[variable];
  function pick(station: Station) {
    const y = station.years.includes(year) ? year : station.years[station.years.length - 1];
    change({ id: station.id, year: y, month });
  }
  const summary = data?.summary;
  const metrics = data?.metrics;
  const observed = data?.series ?? [];
  const curves: Line[] = [
    { name: 'Observed', color: BLUE, values: observed.map((p) => p[variable]) },
  ];
  if (variable === 'wave_m' && metrics)
    curves.push(
      { name: 'Ridge', color: ORANGE, values: observed.map((p) => p.predicted_m) },
      {
        name: 'Persistence',
        color: GRAY,
        values: observed.map((p) => p.persistence_m),
        dashed: true,
      },
    );
  const season = data?.history ?? [];
  const dates = observed.map(
    (p) =>
      p.time.slice(8, 10) + ' ' + MONTHS[month].slice(0, 3) + ' · ' + p.time.slice(11, 16) + ' UTC',
  );
  const peak = observed.reduce(
    (j, p, i) => ((p[variable] ?? -Infinity) > (observed[j][variable] ?? -Infinity) ? i : j),
    0,
  );
  const changePoint = data ? { lat: data.source_lat, lon: data.source_lon } : st;
  return (
    <>
      <div className={s.filterBar}>
        <label className={s.wide}>
          Station
          <select
            value={id}
            onChange={(e) => {
              const st = catalog?.stations.find((p) => p.id === e.target.value);
              if (st) pick(st);
            }}
          >
            {catalog?.stations.map((p) => (
              <option key={p.id} value={p.id}>
                {p.id} · {p.name.split(' - ')[0]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Year
          <select value={year} onChange={(e) => change({ ...selection, year: +e.target.value })}>
            {st?.years
              .slice()
              .reverse()
              .map((y) => (
                <option key={y}>{y}</option>
              ))}
          </select>
        </label>
        <label>
          Month
          <select value={month} onChange={(e) => change({ ...selection, month: +e.target.value })}>
            {MONTHS.slice(1).map((m, i) => (
              <option key={m} value={i + 1}>
                {m}
                {st?.wave_months?.[year]?.includes(i + 1) ? '' : ' · no waves'}
              </option>
            ))}
          </select>
        </label>
        <label>
          Variable
          <select value={variable} onChange={(e) => setVariable(e.target.value as Variable)}>
            {Object.entries(variables).map(([key, [name]]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Lead time
          <select
            value={horizon}
            disabled={year !== catalog?.test_year || variable !== 'wave_m'}
            onChange={(e) => setHorizon(+e.target.value)}
          >
            {(catalog?.horizons || [3, 6, 12, 24]).map((h) => (
              <option key={h} value={h}>
                {h} hours
              </option>
            ))}
          </select>
        </label>
      </div>
      {!data || !summary || !changePoint ? (
        <Loading error={q.isError} retry={q.refetch} />
      ) : (
        <>
          <div className={s.split}>
            <article className={s.card}>
              <div className={s.pad}>
                <div className={s.kicker}>
                  {id} · {MONTHS[month]} {year} · hourly means
                </div>
                <div className={s.four}>
                  <Metric name="Peak wave height" value={show(summary.max_wave_m, 2, ' m')} />
                  <Metric
                    name="Wave coverage"
                    value={summary.wave_hours + ' / ' + summary.hours + ' h'}
                  />
                  <Metric name="Mean wind" value={show(summary.mean_wind_ms, 1, ' m/s')} />
                  <Metric name="Mean temperature" value={show(summary.mean_sst_c, 1, ' °C')} />
                </div>
                <Chart
                  key={args + variable + id}
                  title={title}
                  unit={unit}
                  digits={2}
                  labels={dates}
                  lines={curves}
                  focus={peak}
                  fromZero={['wave_m', 'wind_ms', 'period_s'].includes(variable)}
                  band={
                    metrics && variable === 'wave_m'
                      ? [observed.map((p) => p.lower_m), observed.map((p) => p.upper_m)]
                      : undefined
                  }
                />
                <p className={s.note}>
                  Gaps mark missing data.{' '}
                  {metrics && variable === 'wave_m'
                    ? 'Estimates align with target hours. The band shows a nominal 90% interval calibrated on ' +
                      catalog?.calibration_year +
                      '. Persistence repeats the value from ' +
                      horizon +
                      ' hours earlier.'
                    : 'Model comparisons are available for wave height in ' +
                      catalog?.test_year +
                      '.'}
                </p>
                <a className={s.link} href={BASE + path + '/export.csv' + args}>
                  <Download size={15} />
                  Download hourly CSV
                </a>
              </div>
            </article>
            <aside className={s.card}>
              <OceanMap
                key={id}
                center={changePoint}
                extent={21}
                stations={catalog?.stations}
                stationId={id}
                inspect={pick}
              />
              <div className={s.pad}>
                <div className={s.kicker}>
                  Station {id} · {position(changePoint)}
                </div>
                <h3>{data.station.name}</h3>
                <p className={s.note}>
                  {data.station.provider} · {count(data.station.raw_rows)} archived records. Map
                  markers use the last archived location. The crosshair marks the selected year.
                </p>
                <button
                  className={s.link}
                  onClick={() => {
                    move(changePoint);
                    go('Storm archive');
                  }}
                >
                  Find storms near this station →
                </button>
              </div>
            </aside>
          </div>
          <div className={s.twins}>
            <article className={s.card}>
              <div className={s.pad}>
                <Chart
                  title={MONTHS[month] + ' wave history'}
                  labels={season.map((p) => String(p.year))}
                  xs={season.map((p) => p.year)}
                  compact
                  unit="m"
                  digits={2}
                  focus={season.findIndex((p) => p.year === year)}
                  lines={[
                    {
                      name: 'Monthly mean',
                      color: GREEN,
                      values: season.map((p) => p.mean_wave_m),
                    },
                    { name: 'Maximum', color: BLUE, values: season.map((p) => p.max_wave_m) },
                  ]}
                  onSelect={(i) => change({ ...selection, year: season[i].year })}
                />
                <p className={s.note}>
                  Select a year to inspect it. Monthly summaries use the available hours, so
                  incomplete coverage can affect comparisons.
                </p>
              </div>
            </article>
            <article className={s.card}>
              <div className={s.pad}>
                <div className={s.kicker}>Held-out year · {catalog?.test_year}</div>
                <h3>Wave height at a {horizon}-hour lead</h3>
                {metrics ? (
                  <>
                    <div className={s.stats}>
                      <Metric name="Ridge MAE" value={show(metrics.mae_m, 3, ' m')} />
                      <Metric
                        name="Persistence MAE"
                        value={show(metrics.persistence_mae_m, 3, ' m')}
                      />
                      <Metric name="MAE improvement" value={show(metrics.skill_pct, 2, '%')} />
                      <Metric name="Interval coverage" value={show(metrics.coverage_pct, 1, '%')} />
                    </div>
                    <p className={s.note}>
                      Mean absolute error over {count(metrics.n)} paired hours across the full test
                      year.{' '}
                      {metrics.gain_interval_m
                        ? 'The 95% weekly bootstrap interval for the error reduction is ' +
                          metrics.gain_interval_m.map((v) => show(v, 3)).join(' to ') +
                          ' m. '
                        : ''}
                      For {count(metrics.at_least_3m.n)} hours with waves of at least 3 m, ridge MAE
                      was {show(metrics.at_least_3m.mae_m, 2, ' m')} versus{' '}
                      {show(metrics.at_least_3m.persistence_mae_m, 2, ' m')} for persistence.
                    </p>
                  </>
                ) : (
                  <p className={s.note}>
                    This selection has no held-out score. Training uses data through{' '}
                    {catalog?.train_through}, with {catalog?.calibration_year} reserved for interval
                    calibration.
                  </p>
                )}
                {year !== catalog?.test_year &&
                  catalog &&
                  st?.years.includes(catalog.test_year) && (
                    <button
                      className={s.link}
                      onClick={() => {
                        setVariable('wave_m');
                        change({ ...selection, year: catalog.test_year });
                      }}
                    >
                      Open the test year →
                    </button>
                  )}
              </div>
            </article>
          </div>
          {variable === 'wave_m' && horizon === 6 && year === catalog?.test_year && metrics && (
            <WaveStudy {...selection} />
          )}
          <div className={s.footnote}>
            <Source url={data.source_url}>NOAA source file</Source>
            <Source url={data.station.station_url}>Station details</Source>
            <Source url={BASE + path + '/provenance'}>Quality checks and model weights</Source>
          </div>
        </>
      )}
    </>
  );
}
