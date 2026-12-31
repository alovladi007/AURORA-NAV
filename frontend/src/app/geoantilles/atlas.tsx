'use client';
import { useState } from 'react';
import { ArrowRight, Download, MapPin, Ruler } from 'lucide-react';
import {
  Atlas,
  BASE,
  Catalog,
  Cell,
  Layer,
  Location,
  Profile,
  Relief,
  Section,
  Station,
  Tab,
  count,
  position,
  queryPoint,
  show,
  useOcean,
} from './data';
import { OceanMap } from './map';
import { BLUE, Chart, Loading, Metric, Source } from './chart';
import s from './ocean.module.css';

import type { AirSelection } from './air-selection';

export type Workspace = {
  air: AirSelection;
  setAir: (air: AirSelection) => void;
  location: Location;
  move: (p: Location) => void;
  go: (tab: Tab) => void;
  listen: (st: Station, year?: number, month?: number) => void;
  atlas?: Atlas;
  catalog?: Catalog;
  stormId?: string | null;
  rememberStorm?: (id: string | null) => void;
};
export function Locations({
  location,
  move,
  atlas,
}: Pick<Workspace, 'location' | 'move' | 'atlas'>) {
  const sites = atlas?.sites || [];
  const selected = sites.findIndex((p) => p.lat === location.lat && p.lon === location.lon);
  return (
    <div className={s.location}>
      <label>
        Study area
        <select
          aria-label="Study area"
          value={selected}
          onChange={(e) => {
            const site = sites[+e.target.value];
            if (site) move({ lat: site.lat, lon: site.lon });
          }}
        >
          <option value="-1" disabled>
            Selected coordinates
          </option>
          {sites
            .filter((p) => p.lat <= 30 && p.lon >= -90)
            .map((p) => (
              <option key={p.name} value={sites.indexOf(p)}>
                {p.name}
              </option>
            ))}
        </select>
      </label>
      <form
        className={s.coordinate}
        key={position(location) + queryPoint(location)}
        onSubmit={(e) => {
          e.preventDefault();
          const d = new FormData(e.currentTarget);
          move({ lat: Number(d.get('lat')), lon: Number(d.get('lon')) });
        }}
      >
        <label>
          Latitude
          <input
            name="lat"
            aria-label="Latitude"
            type="number"
            min="0"
            max="30"
            step="any"
            required
            defaultValue={location.lat}
          />
        </label>
        <label>
          Longitude
          <input
            name="lon"
            aria-label="Longitude"
            type="number"
            min="-90"
            max="-45"
            step="any"
            required
            defaultValue={location.lon}
          />
        </label>
        <button className={s.square} aria-label="Inspect coordinates" title="Inspect coordinates">
          <ArrowRight size={16} />
        </button>
      </form>
    </div>
  );
}
const titles = { mean: 'Elevation', sd: 'Variation', negative: 'Below zero' };
const scale: Record<Layer, [string, string, string]> = {
  mean: ['−8,700 m', '0 m', '+5,800 m'],
  sd: ['0 m', 'Std. deviation', '700 m+'],
  negative: ['0%', 'Below 0 m', '100%'],
};
export function AtlasPanel(props: Workspace) {
  const { location, move, go, atlas, catalog, listen } = props;
  const [layer, setLayer] = useState<Layer>('mean');
  const [mode, setMode] = useState<'inspect' | 'section'>('inspect');
  const [to, setTo] = useState<Location>({ lat: 21.35, lon: -64.5 });
  const [pins, setPins] = useState(true);
  const relief = useOcean<Relief>('relief');
  const cell = useOcean<Cell>('relief/point?' + queryPoint(location));
  const profile = useOcean<Profile>('hydrography/profile?' + queryPoint(location));
  const qs =
    'relief/section?lat1=' +
    location.lat +
    '&lon1=' +
    location.lon +
    '&lat2=' +
    to.lat +
    '&lon2=' +
    to.lon;
  const line = useOcean<Section>(mode === 'section' ? qs : null);
  const a = profile.data;
  const p = cell.data;
  const palette = relief.data?.palettes[layer] ?? [];
  const colors = palette.map(
    ([v, color]) =>
      '#' +
      color +
      ' ' +
      ((v - palette[0][0]) / (palette[palette.length - 1][0] - palette[0][0])) * 100 +
      '%',
  );
  return (
    <>
      <div className={s.split}>
        <div className={s.card}>
          <div className={s.toolbar}>
            <div className={s.toggle}>
              {(Object.keys(titles) as Layer[]).map((key) => (
                <button key={key} aria-pressed={layer === key} onClick={() => setLayer(key)}>
                  {titles[key]}
                </button>
              ))}
            </div>
            <label className={s.check}>
              <input type="checkbox" checked={pins} onChange={(e) => setPins(e.target.checked)} />{' '}
              Buoys
            </label>
          </div>
          <OceanMap
            center={location}
            stations={pins ? catalog?.stations : []}
            inspect={(st) => listen(st)}
            layer={layer}
            select={mode === 'inspect' ? move : setTo}
            endpoint={mode === 'section' ? to : undefined}
          />
          <div className={s.mapFooter}>
            <div className={s.colorbar}>
              <div
                style={{
                  background: colors.length
                    ? 'linear-gradient(to right,' + colors.join(',') + ')'
                    : undefined,
                }}
              />
              <div>
                {scale[layer].map((item, i) => (
                  <span
                    key={item}
                    style={
                      layer === 'mean' && i === 1
                        ? { position: 'absolute', left: '60%', transform: 'translateX(-50%)' }
                        : undefined
                    }
                  >
                    {item}
                  </span>
                ))}
              </div>
            </div>
            <span>ETOPO 2022 · 2′ bins</span>
          </div>
          <div className={s.instructions}>
            {mode === 'section'
              ? 'Click the map to move the end of the section.'
              : 'Click a location to inspect it, or a buoy to open its record.'}{' '}
            Drag to pan.
          </div>
        </div>
        <aside className={s.card}>
          <div className={s.toolbar}>
            <div className={s.toggle}>
              <button aria-pressed={mode === 'inspect'} onClick={() => setMode('inspect')}>
                <MapPin size={15} />
                Inspect
              </button>
              <button aria-pressed={mode === 'section'} onClick={() => setMode('section')}>
                <Ruler size={15} />
                Cross-section
              </button>
            </div>
          </div>
          <div className={s.pad}>
            <Locations {...props} />
            {mode === 'inspect' ? (
              <>
                {p ? (
                  <>
                    <div className={s.divider} />
                    <div className={s.kicker}>Local relief · {p.samples} source cells</div>
                    <div className={s.stats}>
                      <Metric name="Mean elevation" value={count(p.mean_m) + ' m'} />
                      <Metric name="Below zero" value={show(p.negative_pct, 1, '%')} />
                      <Metric
                        name="Elevation range"
                        value={count(p.low_m) + ' to ' + count(p.high_m) + ' m'}
                      />
                      <Metric name="Std. deviation" value={count(p.sd_m) + ' m'} />
                    </div>
                  </>
                ) : (
                  <Loading error={cell.isError} retry={cell.refetch} />
                )}
                <div className={s.divider} />
                <div className={s.kicker}>Climate normal · 1991–2020</div>
                {a ? (
                  <>
                    <div className={s.stats}>
                      <Metric
                        name="Surface temperature"
                        value={show(a.levels.find((d) => d.depth_m === 0)?.temperature_c, 2, ' °C')}
                      />
                      <Metric
                        name="Practical salinity"
                        value={show(a.levels.find((d) => d.depth_m === 0)?.salinity, 3)}
                      />
                    </div>
                    <p className={s.note}>
                      Nearest 1° grid center at {position(a)}, {show(a.distance_km, 1, ' km')} away.
                      Coastal depths can differ.
                    </p>
                    <button className={s.link} onClick={() => go('Hydrography')}>
                      Explore the water column <ArrowRight size={15} />
                    </button>
                  </>
                ) : (
                  <Loading error={profile.isError} retry={profile.refetch} />
                )}
              </>
            ) : (
              <>
                <label className={s.end}>
                  Section end
                  <select
                    value={position(to)}
                    onChange={(e) => {
                      const point = atlas?.sites.find((q) => position(q) === e.target.value);
                      if (point) setTo(point);
                    }}
                  >
                    <option value={position(to)}>{position(to)}</option>
                    {atlas?.sites
                      .filter(
                        (q) =>
                          q.lat <= 30 &&
                          q.lon >= -90 &&
                          position(q) !== position(to) &&
                          position(q) !== position(location),
                      )
                      .map((q) => (
                        <option key={q.name} value={position(q)}>
                          {q.name}
                        </option>
                      ))}
                  </select>
                </label>
                {line.data ? (
                  <>
                    <Chart
                      title="Elevation"
                      labels={line.data.points.map((p) => show(p.km, 0, ' km'))}
                      lines={[
                        {
                          name: 'Mean',
                          color: BLUE,
                          values: line.data.points.map((p) => p.mean_m),
                        },
                      ]}
                      band={[
                        line.data.points.map((p) => p.low_m),
                        line.data.points.map((p) => p.high_m),
                      ]}
                      unit="m"
                      digits={0}
                      compact
                    />
                    <p className={s.note}>
                      The band spans the local minimum and maximum. Distance follows a straight line
                      on this map.
                    </p>
                    <a className={s.link} href={BASE + qs + '&format=csv'}>
                      <Download size={15} />
                      Export section
                    </a>
                  </>
                ) : (
                  <Loading error={line.isError} retry={line.refetch} />
                )}
              </>
            )}
          </div>
        </aside>
      </div>
      <div className={s.strip}>
        <div>
          <b>{relief.data ? count(relief.data.cells) : '—'}</b>
          <Source url="https://doi.org/10.25921/fd45-gt74">Elevation cells</Source>
        </div>
        <div>
          <b>{atlas ? count(atlas.paired_levels) : '—'}</b>
          <Source url={BASE + 'hydrography/provenance'}>Paired depth levels</Source>
        </div>
        <div>
          <b>{catalog ? count(catalog.raw_rows) : '—'}</b>
          <Source url={BASE + 'buoys'}>Buoy records</Source>
        </div>
        <div>
          <b>{catalog ? count(catalog.stations.length) : '—'}</b>
          <button className={s.link} onClick={() => go('Buoy lab')}>
            Explore stations →
          </button>
        </div>
      </div>
    </>
  );
}
