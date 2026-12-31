'use client';

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import {
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  LockKeyhole,
  MapPin,
  Plus,
  RotateCw,
} from 'lucide-react';
import { Input } from '@/components/ui/input';
import { API_ENDPOINTS, APIError, apiGet, apiPost, getAuthTokenValue } from '@/lib/api-config';
import { useAuth } from '@/lib/auth-context';
import type { Workspace } from './atlas';
import type { Selection } from './buoy';
import { Metric, Source } from './chart';
import { MONTHS, count, position, show, type Location } from './data';
import s from './ocean.module.css';
import css from './notebook.module.css';

type Props = { context: Workspace; selection: Selection; stormId: string | null };
type Access = { expire: () => void };
type Folder = { id: number; name: string };
type Citation = Location & { source_url: string; sha256: string; digest_scope: string };
type Snapshot = {
  version: number;
  etopo: (Citation & { mean_m: number; samples: number }) | null;
  woa23:
    | (Citation & {
        period: string;
        month: number;
        distance_km: number;
        depth_m: number;
        temperature_c: number;
        salinity: number;
      })
    | null;
  ndbc:
    | (Citation & {
        name: string;
        distance_km: number;
        hours: number;
        wave_hours: number;
        hourly_sha256: string;
        mean_wave_m: number | null;
        mean_wind_ms: number | null;
        mean_sst_c: number | null;
      })
    | null;
  hurdat2:
    | (Citation & {
        name: string;
        max_wind_kt: number | null;
        distance_km: number;
        time: string;
        wind_kt: number | null;
      })
    | null;
  ncep?:
    | (Citation & {
        year: number;
        month: number;
        distance_km: number;
        slp_hpa: number;
        air_sigma995_c: number;
        source_files: Record<string, string>;
      })
    | null;
  warnings: string[];
};
type Note = Location & {
  id: number;
  project_id: number;
  title: string;
  text: string;
  author_id: number | null;
  author_name: string;
  created_at: string;
  station_id: string | null;
  year: number | null;
  month: number | null;
  storm_id: string | null;
  snapshot_sha256: string;
  snapshot: Snapshot;
};
type NotePage = { items: Note[]; total: number; skip: number; limit: number; can_create: boolean };
type Draft = { title: string; text: string; buoy: boolean; storm: boolean; atmosphere: boolean };
const EMPTY: Draft = { title: '', text: '', buoy: false, storm: false, atmosphere: false };
const LIMIT = 20;

function date(value: string, detailed = false) {
  const time = new Date(/Z$|[+-]\d\d:\d\d$/i.test(value) ? value : value + 'Z');
  if (Number.isNaN(time.valueOf())) return value;
  const day = time.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
  return detailed ? day + ' · ' + time.toISOString().slice(11, 16) + ' UTC' : day;
}

function issue(error: unknown) {
  if (error instanceof APIError) {
    if (error.status === 403) return 'You do not have permission to perform this action.';
    if (error.status === 404)
      return 'This selection is no longer available. Check the project and data sources.';
    if (error.status === 503) return 'The notebook could not verify the saved data or its sources.';
    if (error.status === 422) {
      const detail = error.data?.detail;
      return typeof detail === 'string'
        ? detail
        : 'Use plain text without HTML tags and check the selected data sources.';
    }
  }
  return 'Could not reach the notebook. Check your connection and try again.';
}

async function folders(url: string, signal: AbortSignal) {
  const list: Folder[] = [];
  for (;;) {
    const next = await apiGet<Folder[]>(url + '?skip=' + list.length + '&limit=100', {
      signal,
      cache: 'no-store',
    });
    list.push(...next);
    if (next.length < 100) return list;
  }
}

function notes(url: string, signal: AbortSignal) {
  return apiGet<NotePage>(url, { signal, cache: 'no-store' });
}

// Keep private responses in this mounted session only. A different scope or
// page hides the previous result immediately, even before effect cleanup.
function usePrivateRead<T>(
  url: string | null,
  read: (path: string, signal: AbortSignal) => Promise<T>,
  expire: () => void,
) {
  const [revision, refresh] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>();
  const key = revision + ':' + url;
  useEffect(() => {
    if (!url) return;
    const request = new AbortController();
    read(url, request.signal)
      .then((data) => {
        if (!request.signal.aborted) setResult({ key, data });
      })
      .catch((error) => {
        if (request.signal.aborted) return;
        if (error instanceof APIError && error.status === 401) expire();
        else setResult({ key, error: issue(error) });
      });
    return () => request.abort();
  }, [url, read, key, expire]);
  const current = result?.key === key ? result : undefined;
  return { data: current?.data, error: current?.error, retry: () => refresh((n) => n + 1) };
}

function Pending({ error, retry }: { error?: string; retry: () => void }) {
  return error ? (
    <p className={s.notice} role="alert">
      {error} <button onClick={retry}>Retry</button>
    </p>
  ) : (
    <p className={s.note} role="status">
      Loading notebook…
    </p>
  );
}

function SignIn({ expired, done }: { expired: boolean; done: () => void }) {
  const { login } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(false);
    try {
      await login(String(form.get('email')).trim(), String(form.get('password')));
      done();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className={s.card + ' ' + css.signIn}>
      <div>
        <div className={s.kicker}>
          <LockKeyhole size={14} /> Project notebook
        </div>
        <h2>{expired ? 'Sign in again' : 'Keep your research together'}</h2>
        <p className={s.note}>
          Sign in to save a location, add observations and keep a snapshot of the source data with
          your project.
        </p>
      </div>
      <form onSubmit={submit}>
        <label>
          Email
          <Input name="email" type="email" autoComplete="username" required />
        </label>
        <label>
          Password
          <Input name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && (
          <p className={s.notice} role="alert">
            Sign-in failed. Check your credentials and connection.
          </p>
        )}
        <div className={css.row}>
          <button className={s.action} disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
          <Link className={s.link} href="/signup">
            Create an account
          </Link>
        </div>
      </form>
    </section>
  );
}

export function Notebook(props: Props) {
  const { user, isAuthenticated, isLoading } = useAuth();
  const [expired, setExpired] = useState(false);
  const [changed, setChanged] = useState(false);
  const expire = useCallback(() => setExpired(true), []);
  useEffect(() => {
    function sessionChanged(event: StorageEvent) {
      if (event.key === 'access_token' || event.key === null) setChanged(true);
    }
    window.addEventListener('storage', sessionChanged);
    return () => window.removeEventListener('storage', sessionChanged);
  }, []);
  if (isLoading)
    return (
      <p role="status" className={s.note}>
        Checking your session…
      </p>
    );
  if (changed)
    return (
      <p className={s.notice} role="status">
        Your session changed in another tab.{' '}
        <button onClick={() => window.location.reload()}>Reload notebook</button>
      </p>
    );
  if (!user || !isAuthenticated || expired)
    return <SignIn expired={expired} done={() => setExpired(false)} />;
  return <ProjectPicker key={user.id} {...props} expire={expire} />;
}

function ProjectPicker(props: Props & Access) {
  const [orgId, setOrgId] = useState<number>();
  const [projectId, setProjectId] = useState<number>();
  const [saving, setSaving] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const orgs = usePrivateRead(API_ENDPOINTS.ORGANIZATIONS.LIST, folders, props.expire);
  const org = orgs.data?.find((item) => item.id === orgId) ?? orgs.data?.[0];
  const projects = usePrivateRead(
    org ? API_ENDPOINTS.PROJECTS.LIST(org.id) : null,
    folders,
    props.expire,
  );
  const project = projects.data?.find((item) => item.id === projectId) ?? projects.data?.[0];
  const path = org && project ? API_ENDPOINTS.PROJECTS.GET(org.id, project.id) + '/notes' : null;

  return (
    <section aria-label="Project notebook" className={css.book}>
      <div className={s.filterBar + ' ' + css.picker}>
        <h2>
          <BookOpen size={22} /> Project notebook
        </h2>
        <label>
          Organization
          <select
            value={org?.id ?? ''}
            disabled={!org || saving}
            onChange={(e) => {
              setOrgId(Number(e.target.value));
              setProjectId(undefined);
            }}
          >
            {!org && <option value="">No organization selected</option>}
            {orgs.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Project
          <select
            value={project?.id ?? ''}
            disabled={!project || saving}
            onChange={(e) => setProjectId(Number(e.target.value))}
          >
            {!project && <option value="">No project selected</option>}
            {projects.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!orgs.data ? (
        <Pending {...orgs} />
      ) : !org ? (
        <p className={s.notice}>
          Join an organization to use its notebook. <Link href="/orgs">View organizations</Link>
        </p>
      ) : !projects.data ? (
        <Pending {...projects} />
      ) : !project || !path ? (
        <p className={s.notice}>
          This organization has no projects.{' '}
          <Link href={'/orgs/' + org.id + '/projects'}>Open projects</Link>
        </p>
      ) : (
        <ProjectNotes
          key={path}
          {...props}
          path={path}
          project={project}
          saving={saving}
          setSaving={setSaving}
          draft={drafts[path] ?? EMPTY}
          edit={(draft) => setDrafts((previous) => ({ ...previous, [path]: draft }))}
        />
      )}
    </section>
  );
}

type EditorProps = Props &
  Access & {
    path: string;
    project: Folder;
    saving: boolean;
    setSaving: (value: boolean) => void;
    draft: Draft;
    edit: (draft: Draft) => void;
  };

function ProjectNotes(props: EditorProps) {
  const { path, project, expire, saving, context } = props;
  const [skip, setSkip] = useState(0);
  const [choice, choose] = useState<number | 'new'>();
  const [saved, setSaved] = useState<Note>();
  const query = '?skip=' + skip + '&limit=' + LIMIT;
  const page = usePrivateRead(path + query, notes, expire);
  const data = page.data;
  if (!data) return <Pending {...page} />;
  const { items, total, can_create: canCreate } = data;
  const composing = canCreate && (choice === 'new' || (!total && !saved));
  const active = items.find((note) => note.id === choice) ?? saved ?? items[0];
  const range = count(skip + 1) + '–' + count(skip + items.length);

  function select(id?: number | 'new') {
    choose(id);
    setSaved(undefined);
  }
  function turn(offset: number) {
    select();
    setSkip(offset);
  }

  return (
    <div className={css.layout}>
      <aside className={s.card}>
        <div className={s.toolbar}>
          <h3>
            {count(total)} {total === 1 ? 'note' : 'notes'}
          </h3>
          <div className={css.row}>
            <button
              aria-label="Refresh project notes"
              title="Refresh project notes"
              className={css.icon}
              disabled={saving}
              onClick={() => {
                select(composing ? 'new' : undefined);
                page.retry();
              }}
            >
              <RotateCw size={15} />
            </button>
            {canCreate && !composing && (
              <button className={s.action} onClick={() => select('new')}>
                <Plus size={16} />
                New note
              </button>
            )}
          </div>
        </div>
        {!canCreate && (
          <p className={s.instructions}>You have read-only access to this notebook.</p>
        )}
        {items.length ? (
          <div className={css.list} aria-label="Saved notes">
            {items.map((note) => (
              <button
                key={note.id}
                aria-pressed={!composing && note.id === active?.id}
                disabled={saving}
                onClick={() => select(note.id)}
              >
                <strong>{note.title}</strong>
                <span>
                  {note.author_name} · {date(note.created_at)}
                </span>
                <span className={css.coords}>
                  <MapPin size={13} />
                  {position(note)}
                </span>
              </button>
            ))}
          </div>
        ) : (
          <p className={s.pad}>
            {total ? 'There are no more notes on this page.' : 'This notebook is empty.'}
          </p>
        )}
        {total > 0 && (
          <div className={css.pages}>
            <div className={css.row}>
              <span aria-live="polite">
                {items.length ? range + ' of ' + count(total) : 'End of notes'}
              </span>
              <button
                className={css.icon}
                aria-label="Previous notes"
                disabled={saving || skip === 0}
                onClick={() => turn(Math.max(0, skip - LIMIT))}
              >
                <ChevronLeft size={17} />
              </button>
              <button
                className={css.icon}
                aria-label="Next notes"
                disabled={saving || skip + LIMIT >= total}
                onClick={() => turn(skip + LIMIT)}
              >
                <ChevronRight size={17} />
              </button>
            </div>
            {!!items.length && (
              <Export
                url={path + '/export.json' + query}
                expire={expire}
                name={
                  'project-' + project.id + '-notes-' + (skip + 1) + '-' + (skip + items.length)
                }
                label="Export page as JSON"
              />
            )}
          </div>
        )}
      </aside>
      {composing ? (
        <Editor
          {...props}
          onSaved={(note) => {
            setSaved(note);
            choose(note.id);
            setSkip(0);
            page.retry();
          }}
          onDenied={page.retry}
        />
      ) : active ? (
        <Reader
          key={active.id}
          note={active}
          context={context}
          path={path}
          expire={expire}
          saved={saved?.id === active.id}
        />
      ) : (
        <div className={s.card + ' ' + s.pad}>
          Select a saved note to inspect its data snapshot.
        </div>
      )}
    </div>
  );
}

function Editor({
  context,
  selection,
  stormId,
  draft,
  edit,
  saving,
  setSaving,
  path,
  project,
  expire,
  onSaved,
  onDenied,
}: EditorProps & { onSaved: (note: Note) => void; onDenied: () => void }) {
  const [error, setError] = useState('');
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  const { id, year, month } = selection;
  const { air } = context;
  const station = context.catalog?.stations.find((st) => st.id === id && st.years.includes(year));
  const withBuoy = !!station && draft.buoy;
  const withStorm = !!stormId && draft.storm;
  const valid = !!draft.title.trim() && !!draft.text.trim();
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!valid || pending.current) return;
    const request = new AbortController();
    pending.current = request;
    setSaving(true);
    setError('');
    try {
      const note = await apiPost<Note>(
        path,
        {
          title: draft.title.trim(),
          text: draft.text.trim(),
          lat: context.location.lat,
          lon: context.location.lon,
          station_id: withBuoy ? id : null,
          year: withBuoy ? year : null,
          month: withBuoy ? month : null,
          storm_id: withStorm ? stormId : null,
          ...(draft.atmosphere ? { air_year: air.year, air_month: air.month } : {}),
        },
        { signal: request.signal, cache: 'no-store' },
      );
      if (request.signal.aborted) return;
      if (note.project_id !== project.id) throw new Error('Project mismatch');
      edit(EMPTY);
      onSaved(note);
    } catch (err) {
      if (request.signal.aborted) return;
      if (err instanceof APIError && err.status === 401) expire();
      else if (err instanceof APIError && err.status === 403) onDenied();
      else
        setError(
          err instanceof APIError
            ? issue(err)
            : 'Save could not be confirmed. Refresh the note list before trying again.',
        );
    } finally {
      pending.current = null;
      if (!request.signal.aborted) setSaving(false);
    }
  }
  return (
    <article className={s.card}>
      <div className={s.toolbar}>
        <h3>New note</h3>
        <span className={css.coords}>
          <MapPin size={15} />
          {position(context.location)}
        </span>
      </div>
      <form onSubmit={save} className={s.pad + ' ' + css.editor} autoComplete="off">
        <label>
          Title
          <Input
            name="title"
            value={draft.title}
            required
            maxLength={160}
            disabled={saving}
            placeholder="What are you studying?"
            onChange={(e) => edit({ ...draft, title: e.target.value })}
          />
        </label>
        <label>
          Note
          <textarea
            aria-label="Note"
            name="text"
            value={draft.text}
            required
            rows={6}
            maxLength={4000}
            disabled={saving}
            placeholder="Record an observation, comparison or question…"
            onChange={(e) => edit({ ...draft, text: e.target.value })}
          />
          <span className={css.counter}>{count(draft.text.length)} / 4,000</span>
        </label>
        <fieldset className={css.options} disabled={saving}>
          <legend className={s.kicker}>Data snapshot</legend>
          <p>
            Save elevation and the {withBuoy ? MONTHS[month] : 'annual'} averages for water
            temperature and salinity near this point where available.
          </p>
          {station && (
            <label className={s.check}>
              <input
                type="checkbox"
                checked={withBuoy}
                onChange={(e) => edit({ ...draft, buoy: e.target.checked })}
              />
              Include buoy {id} · {MONTHS[month]} {year}
            </label>
          )}
          {stormId && (
            <label className={s.check}>
              <input
                type="checkbox"
                checked={withStorm}
                onChange={(e) => edit({ ...draft, storm: e.target.checked })}
              />
              Include storm {stormId}
            </label>
          )}
          <label className={s.check}>
            <input
              type="checkbox"
              checked={draft.atmosphere}
              onChange={(e) => edit({ ...draft, atmosphere: e.target.checked })}
            />
            Include atmospheric context · {MONTHS[air.month]} {air.year}
          </label>
          <button
            type="button"
            className={s.link}
            onClick={() => {
              if (
                (draft.title || draft.text) &&
                !window.confirm('Leaving the notebook discards unsaved drafts. Open Atmosphere?')
              )
                return;
              context.go('Atmosphere');
            }}
          >
            Choose month in Atmosphere →
          </button>
        </fieldset>
        {error && (
          <p role="alert" className={s.notice}>
            {error}
          </p>
        )}
        <div className={css.submit}>
          <p className={s.note}>
            Shared with members of <strong>{project.name}</strong>. Unsaved drafts last while this
            notebook is open.
          </p>
          <button className={s.action} disabled={!valid || saving}>
            {saving ? 'Saving…' : 'Save note'}
          </button>
        </div>
      </form>
    </article>
  );
}

function Reader({
  note,
  context,
  path,
  expire,
  saved,
}: Access & { note: Note; context: Workspace; path: string; saved: boolean }) {
  const { etopo, woa23, ndbc, hurdat2, ncep, warnings } = note.snapshot;
  const station = context.catalog?.stations.find((item) => item.id === note.station_id);
  const onMap = note.lat >= 0 && note.lat <= 30 && note.lon >= -90 && note.lon <= -45;
  const sources = [
    ['ETOPO', etopo],
    ['WOA23', woa23],
    ['NDBC', ndbc],
    ['HURDAT2', hurdat2],
    ['NCEP/NCAR Reanalysis 1', ncep],
  ] as const;
  return (
    <article className={s.card}>
      <div className={s.toolbar}>
        <span className={css.coords}>
          <MapPin size={15} />
          {position(note)}
        </span>
        <div className={css.row}>
          {onMap ? (
            <button
              className={s.link}
              title="Load these coordinates in the shareable atlas view"
              onClick={() => {
                context.move({ lat: note.lat, lon: note.lon });
                context.go('Ocean atlas');
              }}
            >
              Open on map
            </button>
          ) : (
            <span className={s.note}>Outside the regional map</span>
          )}
          <Export
            url={path + '/' + note.id + '/export.json'}
            name={'project-' + note.project_id + '-note-' + note.id}
            label="Export note as JSON"
            expire={expire}
          />
        </div>
      </div>
      <div className={s.pad}>
        {saved && (
          <p role="status" className={css.saved}>
            <Check size={14} />
            Note saved
          </p>
        )}
        <h2>{note.title}</h2>
        <p className={s.note}>
          {note.author_name} · <time dateTime={note.created_at}>{date(note.created_at, true)}</time>
        </p>
        <p className={css.text}>{note.text}</p>
        <div className={s.divider} />
        <div className={s.kicker}>Saved data snapshot</div>
        <div className={css.metrics}>
          {etopo && (
            <Metric
              name="Mean elevation"
              value={show(etopo.mean_m, 0, ' m')}
              sub={etopo.samples ? 'ETOPO · ' + etopo.samples + ' cells' : 'ETOPO'}
            />
          )}
          {woa23 && (
            <>
              <Metric
                name="Water temperature"
                value={show(woa23.temperature_c, 2, ' °C')}
                sub={'WOA23 · ' + show(woa23.depth_m, 0, ' m depth')}
              />
              <Metric name="Practical salinity" value={show(woa23.salinity, 3)} sub="WOA23" />
            </>
          )}
        </div>
        {woa23?.period && (
          <p className={s.note}>
            {MONTHS[woa23.month]} normal for {woa23.period} · nearest wet cell{' '}
            {show(woa23.distance_km, 1, ' km')} away
          </p>
        )}
        {ncep && (
          <>
            <h3>
              Atmosphere · {MONTHS[ncep.month]} {ncep.year}
            </h3>
            <p className={s.note}>
              NCEP/NCAR monthly means at {position(ncep)} · {show(ncep.distance_km, 1, ' km')}{' '}
              from the saved location
            </p>
            <div className={css.metrics}>
              <Metric name="Mean sea level pressure" value={show(ncep.slp_hpa, 2, ' hPa')} />
              <Metric
                name="Air temperature at sigma 0.995"
                value={show(ncep.air_sigma995_c, 2, ' °C')}
              />
            </div>
            {onMap && (
              <button
                className={s.link}
                title="Load the saved coordinates and month in the shareable Atmosphere view"
                onClick={() => {
                  context.move({ lat: note.lat, lon: note.lon });
                  context.setAir({ ...context.air, year: ncep.year, month: ncep.month });
                  context.go('Atmosphere');
                }}
              >
                Open atmospheric month
              </button>
            )}
          </>
        )}
        {note.station_id && note.month && note.year && (
          <>
            <h3>
              Buoy {note.station_id} · {MONTHS[note.month]} {note.year}
            </h3>
            {ndbc?.name && (
              <p className={s.note}>
                {ndbc.name} · {show(ndbc.distance_km, 1, ' km')} away · {ndbc.wave_hours} of{' '}
                {ndbc.hours} hours with waves
              </p>
            )}
            {ndbc && (
              <div className={css.metrics}>
                <Metric name="Mean wave height" value={show(ndbc.mean_wave_m, 2, ' m')} />
                <Metric name="Mean wind" value={show(ndbc.mean_wind_ms, 1, ' m/s')} />
                <Metric name="Mean sea temperature" value={show(ndbc.mean_sst_c, 2, ' °C')} />
              </div>
            )}
            {station && (
              <button
                className={s.link}
                onClick={() => context.listen(station, note.year!, note.month!)}
              >
                Open buoy month
              </button>
            )}
          </>
        )}
        {note.storm_id && (
          <>
            <h3>
              {hurdat2?.name || 'Storm'} · {note.storm_id}
            </h3>
            {hurdat2 && (
              <div className={css.metrics}>
                <Metric name="Peak storm wind" value={show(hurdat2.max_wind_kt, 0, ' kt')} />
                <Metric name="Nearest recorded fix" value={show(hurdat2.distance_km, 1, ' km')} />
                {hurdat2.time && (
                  <Metric
                    name="Wind at nearest fix"
                    value={show(hurdat2.wind_kt, 0, ' kt')}
                    sub={date(hurdat2.time, true)}
                  />
                )}
              </div>
            )}
          </>
        )}
        {warnings?.map((warning, i) => (
          <p key={i} className={s.notice}>
            {warning}
          </p>
        ))}
        <details className={s.details}>
          <summary>Sources and checksums</summary>
          <p className={s.note}>Snapshot v{note.snapshot.version} · SHA-256</p>
          <code>{note.snapshot_sha256}</code>
          {sources.map(
            ([label, source]) =>
              source && (
                <div className={css.citation} key={label}>
                  <Source url={source.source_url}>{label}</Source>
                  {source.digest_scope && (
                    <p>
                      {source.digest_scope} · {position(source)}
                    </p>
                  )}
                  <code>{source.sha256}</code>
                </div>
              ),
          )}
          {ndbc?.hourly_sha256 && (
            <div className={css.citation}>
              <p>Hourly buoy observations · SHA-256</p>
              <code>{ndbc.hourly_sha256}</code>
            </div>
          )}
          {ncep &&
            Object.entries(ncep.source_files).map(([file, digest]) => (
              <div className={css.citation} key={file}>
                <p>NCEP/NCAR · {file} · SHA-256</p>
                <code>{digest}</code>
              </div>
            ))}
        </details>
      </div>
    </article>
  );
}

function Export({
  url,
  name,
  label,
  expire,
}: Access & { url: string; name: string; label: string }) {
  const pending = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => () => pending.current?.abort(), []);
  async function download() {
    const token = getAuthTokenValue();
    if (!token) return expire();
    if (pending.current) return;
    const request = new AbortController();
    pending.current = request;
    setBusy(true);
    setError('');
    try {
      // Preserve the server's exact JSON bytes, including numeric precision.
      const response = await fetch(url, {
        headers: { Authorization: 'Bearer ' + token },
        cache: 'no-store',
        redirect: 'error',
        signal: request.signal,
      });
      if (!response.ok) throw new APIError(response.status, response.statusText);
      const file = await response.blob();
      if (request.signal.aborted || token !== getAuthTokenValue()) return;
      const link = document.createElement('a');
      link.href = URL.createObjectURL(file);
      link.download = 'geoantilles-' + name + '.json';
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (err) {
      if (request.signal.aborted) return;
      if (err instanceof APIError && err.status === 401) expire();
      else setError(issue(err));
    } finally {
      pending.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }
  return (
    <div>
      <button className={s.link} disabled={busy} onClick={download}>
        <Download size={15} />
        {busy ? 'Exporting…' : label}
      </button>
      {error && (
        <p className={s.notice} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
