'use client';
import { useState } from 'react';
import { Download } from 'lucide-react';
import { BASE, MONTHS, Profile, Cycle, Grid, position, queryPoint, show, useOcean } from './data';
import { BLUE, GREEN, ORANGE, Chart, Loading, Metric, Source } from './chart';
import { Travel } from './travel';
import { Locations, Workspace } from './atlas';
import { OceanMap } from './map';
import s from './ocean.module.css';

const vars = {
  temperature_c: { name: 'Temperature', unit: '°C', color: ORANGE },
  salinity: { name: 'Salinity', unit: 'PSU', color: GREEN },
  sound_speed_m_s: { name: 'Sound speed', unit: 'm/s', color: BLUE },
};
type Var = keyof typeof vars;
type Comparison = { levels: ({ depth_m: number } & Record<`delta_${Var}`, number | null>)[] };
export function Hydrography(props: Workspace) {
  const { location, move, atlas } = props;
  const [month, setMonth] = useState(0);
  const [period, setPeriod] = useState('1991-2020');
  const [variable, setVariable] = useState<Var>('temperature_c');
  const [depth, setDepth] = useState(0);
  const settings = vars[variable];
  const params = queryPoint(location) + '&month=' + month + '&period=' + period;
  const q = useOcean<Profile>('hydrography/profile?' + params);
  const data = q.data;
  const layer = useOcean<Grid>(
    'hydrography/grid?depth_m=' +
      depth +
      '&month=' +
      month +
      '&period=' +
      period +
      '&west=-90&north=30',
  );
  const cycle = useOcean<Cycle>('hydrography/cycle?' + queryPoint(location) + '&depth_m=' + depth);
  const reference = period === '1971-2000' ? '1991-2020' : '1971-2000';
  const comp = useOcean<Comparison>(
    month === 0 ? 'hydrography/compare?' + params + '&reference_period=' + reference : null,
  );
  const selected = data?.levels.find((p) => p.depth_m === depth);
  const difference = comp.data?.levels.find((p) => p.depth_m === depth)?.[`delta_${variable}`];
  const index = data?.levels.findIndex((p) => p.depth_m === depth) ?? 0;
  return (
    <>
      <div className={s.split}>
        <section className={s.card}>
          <div className={s.toolbar}>
            <div className={s.toggle}>
              {(Object.keys(vars) as Var[]).map((v) => (
                <button key={v} aria-pressed={v === variable} onClick={() => setVariable(v)}>
                  {vars[v].name}
                </button>
              ))}
            </div>
            <label className={s.inline}>
              Depth
              <select
                aria-label="Grid depth"
                value={depth}
                onChange={(e) => setDepth(+e.target.value)}
              >
                {!selected && <option value={depth}>{depth} m</option>}
                {data?.levels.map((p) => (
                  <option key={p.depth_m} value={p.depth_m}>
                    {p.depth_m} m
                  </option>
                ))}
              </select>
            </label>
          </div>
          <OceanMap
            center={location}
            select={(p) => {
              move(p);
              setDepth(0);
            }}
            field={layer.data}
            variable={variable}
          />
          <div className={s.instructions}>
            {layer.isError
              ? 'Layer unavailable'
              : layer.data
                ? layer.data.points.length +
                  ' paired cells · ' +
                  settings.name +
                  ' (' +
                  settings.unit +
                  ') at ' +
                  depth +
                  ' m'
                : 'Loading layer…'}{' '}
            · Gaps expose the relief map. Click to sample a column.
          </div>
        </section>
        <aside className={s.card}>
          <div className={s.pad}>
            <Locations
              {...props}
              move={(p) => {
                move(p);
                setDepth(0);
              }}
            />
            <div className={s.pair}>
              <label>
                Climate normal
                <select
                  value={period}
                  onChange={(e) => {
                    setPeriod(e.target.value);
                    setMonth(0);
                    setDepth(0);
                  }}
                >
                  {Object.keys(atlas?.periods ?? { '1991-2020': [] }).map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
              </label>
              <label>
                Time field
                <select
                  value={month}
                  onChange={(e) => {
                    setMonth(+e.target.value);
                    setDepth(0);
                  }}
                >
                  {(atlas?.periods[period] ?? [0]).map((i) => (
                    <option key={i} value={i}>
                      {MONTHS[i]}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {!data ? (
              <Loading error={q.isError} retry={q.refetch} />
            ) : (
              <>
                <div className={s.divider} />
                <div className={s.kicker}>Grid center · {position(data)}</div>
                <div className={s.stats}>
                  <Metric
                    name={settings.name + ' at ' + depth + ' m'}
                    value={show(
                      selected?.[variable],
                      variable === 'salinity' ? 3 : 2,
                      ' ' + settings.unit,
                    )}
                  />
                  <Metric
                    name="Thermocline proxy"
                    value={show(data.summary.thermocline_depth_m, 1, ' m')}
                  />
                  <Metric
                    name="Paired levels"
                    value={data.levels.length}
                    sub={'Through ' + data.summary.max_depth_m + ' m'}
                  />
                  <Metric
                    name="Minimum sound speed"
                    value={show(data.summary.min_sound_speed_m_s, 1, ' m/s')}
                    sub={
                      data.summary.min_sound_speed_depth_m == null
                        ? ''
                        : 'At ' + data.summary.min_sound_speed_depth_m + ' m'
                    }
                  />
                </div>
                <p className={s.note}>
                  {show(data.distance_km, 1, ' km')} from the selected point.{' '}
                  {selected
                    ? 'Local counts at this level include ' +
                      (selected.temperature_count ?? 'unknown') +
                      ' temperature and ' +
                      (selected.salinity_count ?? 'unknown') +
                      ' salinity measurements.'
                    : 'No paired values at this level.'}
                </p>
                {difference != null && (
                  <p className={s.note}>
                    Difference from {reference} at {depth} m is {difference > 0 ? '+' : ''}
                    {show(difference, 3, ' ' + settings.unit)}. Overlapping periods cannot establish
                    a trend.
                  </p>
                )}
                <a className={s.link} href={BASE + 'hydrography/profile.csv?' + params}>
                  <Download size={15} />
                  Export profile
                </a>
              </>
            )}
          </div>
        </aside>
      </div>
      {data && (
        <div className={s.twins}>
          <div className={s.card}>
            <div className={s.pad}>
              <Chart
                title={settings.name + ' by depth'}
                compact
                labels={data.levels.map((p) => p.depth_m + ' m')}
                xs={data.levels.map((p) => p.depth_m)}
                lines={[
                  {
                    name: MONTHS[month],
                    color: settings.color,
                    values: data.levels.map((p) => p[variable]),
                  },
                ]}
                unit={settings.unit}
                digits={variable === 'salinity' ? 3 : 2}
                focus={Math.max(0, index)}
                onSelect={(i) => setDepth(data.levels[i].depth_m)}
              />
              <p className={s.note}>
                Depth increases to the right. The deepest reported level does not locate the
                seafloor.
              </p>
            </div>
          </div>
          <div className={s.card}>
            <div className={s.pad}>
              {cycle.data ? (
                <Chart
                  title={'1991–2020 cycle at ' + depth + ' m'}
                  labels={MONTHS.slice(1).map((m) => m.slice(0, 3))}
                  lines={[
                    {
                      name: settings.name,
                      color: settings.color,
                      values: MONTHS.slice(1).map(
                        (_, i) =>
                          cycle.data?.months.find((p) => p.month === i + 1)?.[variable] ?? null,
                      ),
                    },
                  ]}
                  unit={settings.unit}
                  compact
                  digits={variable === 'salinity' ? 3 : 2}
                  focus={month ? month - 1 : 0}
                  onSelect={(i) => {
                    setMonth(i + 1);
                    setPeriod('1991-2020');
                  }}
                />
              ) : cycle.isError ? (
                <p className={s.note}>
                  Monthly data are unavailable for this depth. Choose a shallower level.
                </p>
              ) : (
                <Loading />
              )}
              <p className={s.note}>
                Select a month on the graph to explore that field. Monthly climatology extends to
                1,500 m.
              </p>
            </div>
          </div>
        </div>
      )}
      {data && <Travel profile={data} params={params} />}
      {data && (
        <div className={s.footnote}>
          <Source url={data.source_url}>NOAA World Ocean Atlas 2023</Source>
          <span>
            {data.warnings.join(' ')} Sound speeds are estimates within the Mackenzie equation’s
            range. Practical salinity is dimensionless.
          </span>
        </div>
      )}
    </>
  );
}
