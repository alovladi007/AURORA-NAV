'use client';
import { Download } from 'lucide-react';
import { BASE, MONTHS, count, position, queryPoint, show, useOcean, type Location } from './data';
import { BLUE, ORANGE, GRAY, GREEN, Chart, Loading, Metric, Source } from './chart';
import s from './ocean.module.css';

type Names = 'ridge' | 'climatology' | 'persistence';
type Scores = { mae: number; rmse: number };
type Baseline = Scores & { gain: number; gain_pct: number | null; interval: [number, number] };
type Series = Location & {
  year: number;
  distance_km: number;
  unit: string;
  notice: string;
  test: [number, number];
  coverage?: {
    training_years: number[];
    training_target_years: number[];
    validation_target_years: number[];
  };
  node_year_mae: Record<Names, number>;
  scores: { n: number; ridge: Scores; climatology: Baseline; persistence: Baseline };
  series: ({ month: number; origin: string; actual: number } & Record<Names, number>)[];
};
type Props = {
  location: Location;
  field: 'slp' | 'air';
  year: number;
  hasPreviousYear: boolean;
  month: number;
  setYear: (v: number) => void;
  setMonth: (v: number) => void;
};

export function Outlook({
  location,
  field,
  year,
  hasPreviousYear,
  month,
  setYear,
  setMonth,
}: Props) {
  const path =
    'reanalysis/outlook/series?' + queryPoint(location) + '&field=' + field + '&year=' + year;
  const result = useOcean<Series>(year >= 2001 ? path : null);
  const d = result.data;
  const variable = field === 'slp' ? 'Mean sea level pressure' : 'Air temperature at sigma 0.995';
  if (year < 2001)
    return (
      <article className={s.card} style={{ marginTop: 18 }}>
        <div className={s.pad}>
          <div className={s.kicker}>One-month prediction experiment</div>
          <h3>
            {year <= 1990
              ? 'Training period'
              : hasPreviousYear
                ? 'Validation period'
                : 'History for validation'}
          </h3>
          {!hasPreviousYear && (
            <p className={s.note}>
              The model needs measurements from 12 months earlier. Without {year - 1} in the
              archive, {year} can supply history for later estimates but has no prediction targets.
              {year <= 1990 && ' Its measurements still contribute to the training climatology.'}
            </p>
          )}
          <p className={s.note}>
            The comparison reserves 2001–2025 for testing. Choose a year in that period to compare
            the month-ahead estimates to the reanalysis.
          </p>
          <button className={s.link} onClick={() => setYear(2024)}>
            Explore the 2024 test year →
          </button>
        </div>
      </article>
    );
  if (!d) return <Loading error={result.isError} retry={result.refetch} />;
  const measure = (n: number) =>
    show(n, n !== 0 && Math.abs(n) < 0.001 ? 5 : 3, ' ' + d.unit);
  return (
    <article className={s.card} style={{ marginTop: 18 }}>
      <div className={s.pad}>
        <div className={s.kicker}>One-month prediction experiment · {d.year}</div>
        <h2>
          {variable} at {position(d)}
        </h2>
        <p className={s.note}>
          This node is {show(d.distance_km, 1, ' km')} from the selected map point. Each estimate
          uses data through the previous month. The January estimate uses information through
          December {d.year - 1}. Select a month to update the map above.
        </p>
        <Chart
          title="Monthly means"
          key={path}
          unit={d.unit}
          focus={month - 1}
          digits={2}
          onSelect={(i) => setMonth(i + 1)}
          labels={d.series.map((r) => MONTHS[r.month].slice(0, 3) + ' · ' + r.origin + ' input')}
          lines={[
            { name: 'Reanalysis', color: BLUE, values: d.series.map((r) => r.actual) },
            { name: 'Ridge', color: ORANGE, values: d.series.map((r) => r.ridge) },
            { name: 'Climatology', color: GREEN, values: d.series.map((r) => r.climatology) },
            {
              name: 'Anomaly persistence',
              color: GRAY,
              dashed: true,
              values: d.series.map((r) => r.persistence),
            },
          ]}
        />
        <p className={s.note}>
          Mean absolute error for the 12 months at this node was {measure(d.node_year_mae.ridge)}{' '}
          for ridge, {measure(d.node_year_mae.climatology)} for climatology and{' '}
          {measure(d.node_year_mae.persistence)} for persistence.
        </p>
        <div className={s.kicker}>Every regional node · {d.test.join('–')}</div>
        <div className={s.four}>
          <Metric name="Ridge MAE" value={measure(d.scores.ridge.mae)} />
          <Metric name="Climatology MAE" value={measure(d.scores.climatology.mae)} />
          <Metric name="Persistence MAE" value={measure(d.scores.persistence.mae)} />
          <Metric name="Node-months" value={count(d.scores.n)} />
        </div>
        <p className={s.note}>
          The map uses a 1991–2020 reference. This experiment averages each calendar month over
          the available training years in 1948–1990. Anomaly persistence adds the previous
          month’s departure from its own training average to the target month’s average.
        </p>
        <p className={s.note}>
          A positive gain means ridge reduced mean absolute error. Each 95% interval resamples
          complete test years. An interval that includes zero leaves the direction uncertain.
        </p>
        {(['climatology', 'persistence'] as const).map((name) => {
          const { gain, interval } = d.scores[name];
          return (
            <p className={s.note} key={name}>
              Against {name}, the gain was {measure(gain)}. The interval spans{' '}
              {interval.map(measure).join(' to ')}.
            </p>
          );
        })}
        <p className={s.note}>{d.notice}</p>
        {d.coverage && (
          <details className={s.note}>
            <summary>Years used in this experiment</summary>
            <p>Monthly averages use {d.coverage.training_years.join(', ')}.</p>
            <p>Training targets use {d.coverage.training_target_years.join(', ')}.</p>
            <p>Validation targets use {d.coverage.validation_target_years.join(', ')}.</p>
          </details>
        )}
        <div className={s.footnote}>
          <a className={s.link} href={BASE + path + '&format=csv'} download>
            <Download size={15} />
            Download monthly estimates
          </a>
          <Source url={BASE + 'reanalysis/outlook'}>
            Model design, validation and annual results
          </Source>
        </div>
      </div>
    </article>
  );
}
