'use client';
import { useState } from 'react';
import { Download } from 'lucide-react';
import { BASE, MONTHS, count, show, useOcean } from './data';
import { BLUE, ORANGE, GRAY, GREEN, Chart, Loading, Metric, Source } from './chart';
import type { Selection } from './buoy';
import s from './ocean.module.css';
import css from './wave.module.css';

type Baseline = { mae_m: number; mean_gain_m: number; gain_ci95_m: number[] | null };
type Comparison = {
  n: number;
  weeks: number;
  transformer_mae_m: number;
  coverage_pct: number;
  interval_width_m: number;
  beyond_change_limit: number;
  ridge: Baseline;
  persistence: Baseline;
};
type Hour = {
  time: string;
  observed_m: number | null;
  median_m: number | null;
  ridge_m: number | null;
  persistence_m: number | null;
  p05_m: number | null;
  p95_m: number | null;
  paired: boolean;
};
type Study = {
  year: number;
  monthly: Comparison | null;
  annual: Comparison;
  pooled: Comparison;
  at_least_3m: Comparison | null;
  series: Hour[];
  weights_sha256: string;
};
const scopes = {
  monthly: 'This month',
  annual: 'This station',
  pooled: 'All stations',
  at_least_3m: 'Waves ≥ 3 m',
};
export function WaveStudy({ id, year, month }: Selection) {
  const [view, scope] = useState<keyof typeof scopes>('pooled');
  const endpoint = 'wave-model/' + id;
  const args = '?month=' + month;
  const result = useOcean<Study>(endpoint + args);
  const data = result.data;
  if (!data) return <Loading error={result.isError} retry={result.refetch} />;
  if (data.year !== year) return null;
  const comparison = data[view];
  const series = data.series;
  const labels = series.map(
    (p) =>
      p.time.slice(8, 10) + ' ' + MONTHS[month].slice(0, 3) + ' · ' + p.time.slice(11, 16) + ' UTC',
  );
  const peak = series.reduce(
    (j, p, i) => ((p.observed_m ?? -Infinity) > (series[j].observed_m ?? -Infinity) ? i : j),
    0,
  );
  const participants =
    view === 'monthly' || view === 'annual' ? 'Station ' + id : 'All test stations';
  const period = view === 'monthly' ? MONTHS[month] + ' ' + year : year;
  return (
    <article className={s.card + ' ' + css.study}>
      <div className={s.pad}>
        <div className={s.kicker}>Six-hour experiment · Test year {year}</div>
        <h3>Can a Transformer improve on the simpler forecasts?</h3>
        <p className={s.note}>
          At each hour the network reads up to 32 hours of wave height, wind speed and dominant
          period. It estimates how much the waves will change over six hours. Persistence carries
          the last height forward. Ridge uses a linear model fitted to each buoy.
        </p>
        <div className={css.views} role="group" aria-label="Comparison sample">
          {(Object.keys(scopes) as (keyof typeof scopes)[]).map((key) => (
            <button key={key} aria-pressed={key === view} onClick={() => scope(key)}>
              {scopes[key]}
            </button>
          ))}
        </div>
        <div aria-live="polite">
          <div className={s.kicker}>
            {participants} · {period}
            {view === 'at_least_3m' ? ' · observed height ≥ 3 m' : ''}
          </div>
          {comparison ? (
            <>
              <div className={s.four}>
                <Metric
                  name="Transformer MAE"
                  value={show(comparison.transformer_mae_m, 4, ' m')}
                />
                <Metric name="Ridge MAE" value={show(comparison.ridge.mae_m, 4, ' m')} />
                <Metric
                  name="Persistence MAE"
                  value={show(comparison.persistence.mae_m, 4, ' m')}
                />
                <Metric name="Shared targets" value={count(comparison.n)} />
              </div>
              <p className={s.note}>
                Lower mean absolute error is better. On hours with all three estimates and a
                measurement, ridge error minus Transformer error averaged{' '}
                {show(comparison.ridge.mean_gain_m * 100, 2, ' cm')}.{' '}
                {comparison.ridge.gain_ci95_m
                  ? 'The 95% weekly block bootstrap interval spans ' +
                    comparison.ridge.gain_ci95_m.map((v) => show(v * 100, 2)).join(' to ') +
                    ' cm.'
                  : 'Fewer than eight weeks had shared measurements, so no interval is shown.'}{' '}
                The neural band covered {show(comparison.coverage_pct, 1, '%')} of observations,
                with a mean width of {show(comparison.interval_width_m, 2, ' m')}. Changes exceeded
                the model’s ±2 m limit in {count(comparison.beyond_change_limit)} shared hours.
              </p>
            </>
          ) : (
            <p className={s.note}>
              No paired wave observations for this sample. Try a different month or station.
            </p>
          )}
        </div>
        <details className={css.detail}>
          <summary>
            Compare hourly estimates for {id} · {MONTHS[month]} {year}
          </summary>
          <Chart
            key={id + args}
            title="Significant wave height"
            unit="m"
            digits={2}
            labels={labels}
            focus={peak}
            fromZero
            lines={[
              { name: 'Measured', color: BLUE, values: series.map((p) => p.observed_m) },
              { name: 'Transformer', color: GREEN, values: series.map((p) => p.median_m) },
              { name: 'Ridge', color: ORANGE, values: series.map((p) => p.ridge_m) },
              {
                name: 'Persistence',
                color: GRAY,
                values: series.map((p) => p.persistence_m),
                dashed: true,
              },
            ]}
            band={[series.map((p) => p.p05_m), series.map((p) => p.p95_m)]}
          />
          <p className={s.note}>
            The band marks the uncalibrated 5th to 95th percentiles of model estimates. Gaps
            indicate missing inputs or observations. Every estimate is aligned with its target hour.
            The download includes the shared scoring mask.
          </p>
        </details>
        <div className={s.footnote}>
          <a className={s.link} href={BASE + endpoint + '/export.csv' + args}>
            <Download size={15} />
            Download comparison CSV
          </a>
          <Source url={BASE + 'wave-model/status'}>Training history and test scores</Source>
        </div>
      </div>
    </article>
  );
}
