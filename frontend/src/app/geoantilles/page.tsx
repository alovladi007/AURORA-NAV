'use client';
import { useEffect, useState } from 'react';
import { Globe2, Layers, Waves, Wind, CloudSun, BookOpen, Link2, NotebookPen } from 'lucide-react';
import { Atlas, Catalog, DEFAULT, Location, Tab, useOcean } from './data';
import { AtlasPanel, Workspace } from './atlas';
import { Hydrography } from './hydrography';
import { BuoyPanel, Selection } from './buoy';
import { defaultAir, readAir, writeAir } from './air-selection';
import { Atmosphere } from './atmosphere';
import { StormPanel } from './storms';
import { Notebook } from './notebook';
import { AssistantPanel } from './assistant';
import s from './ocean.module.css';

const pages = [
  ['Ocean atlas', 'atlas', Globe2],
  ['Hydrography', 'profiles', Layers],
  ['Buoy lab', 'buoys', Waves],
  ['Storm archive', 'storms', Wind],
  ['Atmosphere', 'air', CloudSun],
  ['Ocean AI', 'library', BookOpen],
] as const;
const defaultStation = { id: '41043', year: 2025, month: 8 };
export default function GeoAntilles() {
  const [tab, setTab] = useState<Tab>('Ocean atlas');
  const [location, move] = useState<Location>(DEFAULT);
  const [selection, choose] = useState<Selection>(defaultStation);
  const [air, setAir] = useState(defaultAir);
  const [stormId, setStormId] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [share, setShare] = useState('');
  const catalog = useOcean<Catalog>('buoys');
  const atlas = useOcean<Atlas>('hydrography/catalog');
  useEffect(() => {
    function read() {
      const query = new URLSearchParams(window.location.search);
      setAir(readAir(query));
      const storm = query.get('storm') || '';
      setStormId(/^AL[0-9]{6}$/.test(storm) ? storm : null);
      setTab(
        query.get('view') === 'notebook'
          ? 'Notebook'
          : (pages.find((e) => e[1] === query.get('view'))?.[0] ?? 'Ocean atlas'),
      );
      const lat = Number(query.get('lat')),
        lon = Number(query.get('lon'));
      move(
        !!query.get('lat')?.trim() &&
          !!query.get('lon')?.trim() &&
          lat >= 0 &&
          lat <= 30 &&
          lon >= -90 &&
          lon <= -45
          ? { lat, lon }
          : DEFAULT,
      );
      const id = query.get('station') || '',
        year = Number(query.get('year')),
        month = Number(query.get('month'));
      choose(
        /^\d{5}$/.test(id) &&
          Number.isInteger(year) &&
          year >= 1970 &&
          year <= 2100 &&
          Number.isInteger(month) &&
          month >= 1 &&
          month <= 12
          ? { id, year, month }
          : defaultStation,
      );
      setReady(true);
    }
    read();
    window.addEventListener('popstate', read);
    return () => window.removeEventListener('popstate', read);
  }, []);
  useEffect(() => {
    if (!ready || !catalog.data) return;
    const st = catalog.data.stations.find((s) => s.id === selection.id);
    if (!st || !st.years.includes(selection.year)) {
      const fallback = catalog.data.stations[0];
      if (fallback)
        choose({ id: fallback.id, year: fallback.years[fallback.years.length - 1], month: 8 });
    }
  }, [ready, selection, catalog.data]);
  useEffect(() => {
    if (!ready) return;
    const query = new URLSearchParams(window.location.search);
    const view = tab === 'Notebook' ? 'notebook' : pages.find((e) => e[0] === tab)![1];
    const next = new URLSearchParams({
      view,
      lat: String(location.lat),
      lon: String(location.lon),
      station: selection.id,
      year: String(selection.year),
      month: String(selection.month),
    });
    writeAir(next, air);
    if (stormId) next.set('storm', stormId);
    const url = window.location.pathname + '?' + next.toString();
    if (query.has('view') && query.get('view') !== view) window.history.pushState(null, '', url);
    else window.history.replaceState(null, '', url);
    setShare('');
  }, [tab, location, selection, stormId, air, ready]);
  const context: Workspace = {
    air,
    setAir,
    location,
    move,
    stormId,
    rememberStorm: setStormId,
    go: setTab,
    catalog: catalog.data,
    atlas: atlas.data,
    listen: (st, year, month) => {
      const y = year ?? st.years[st.years.length - 1];
      choose({
        id: st.id,
        year: y,
        month: month ?? (st.wave_months[y]?.includes(8) ? 8 : (st.wave_months[y]?.[0] ?? 8)),
      });
      setTab('Buoy lab');
    },
  };
  return (
    <div className={s.wrap}>
      <header className={s.header}>
        <div>
          <div className={s.kicker}>AURORA-NAV &nbsp; / &nbsp; Ocean research</div>
          <h1>GeoAntilles</h1>
        </div>
        <div className={s.share}>
          <span>Historical data · Research use only</span>
          <button aria-pressed={tab === 'Notebook'} onClick={() => setTab('Notebook')}>
            <NotebookPen size={15} />
            Notebook
          </button>
          <button
            title="Copy this view, location, station month and atmospheric selection"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(window.location.href);
                setShare('Link copied');
              } catch {
                setShare('Copy the address bar');
              }
            }}
          >
            <Link2 size={15} />
            {share || 'Copy view link'}
          </button>
        </div>
      </header>
      <nav aria-label="Research tools" className={s.nav}>
        {pages.map(([title, slug, Icon]) => (
          <button
            key={slug}
            aria-current={tab === title ? 'page' : undefined}
            onClick={() => setTab(title)}
          >
            <Icon size={17} />
            {title}
          </button>
        ))}
      </nav>
      {(catalog.isError || atlas.isError) && (
        <div role="alert" className={s.notice}>
          Could not reach the {catalog.isError ? 'buoy' : 'climate'} archive.{' '}
          <button
            onClick={() => {
              catalog.refetch();
              atlas.refetch();
            }}
          >
            Retry connection
          </button>
        </div>
      )}
      {tab === 'Ocean atlas' && <AtlasPanel {...context} />}
      {tab === 'Hydrography' && <Hydrography {...context} />}
      {tab === 'Buoy lab' && <BuoyPanel {...context} selection={selection} change={choose} />}
      {tab === 'Storm archive' && <StormPanel {...context} />}
      {tab === 'Atmosphere' && <Atmosphere {...context} />}
      {tab === 'Notebook' && <Notebook context={context} selection={selection} stormId={stormId} />}
      {tab === 'Ocean AI' && <AssistantPanel context={context} selection={selection} />}
      <p className={s.disclaimer}>
        Historical research and simulation only. The gridded data, storm tracks and model estimates
        are unsuitable for navigation or real-time safety decisions.
      </p>
    </div>
  );
}
