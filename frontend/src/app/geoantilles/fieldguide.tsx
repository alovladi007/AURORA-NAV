'use client';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { BookMarked, MapPin, Search } from 'lucide-react';
import { apiPost } from '@/lib/api-config';
import { MONTHS, position } from './data';
import { Source, Loading } from './chart';
import type { Workspace } from './atlas';
import type { Selection } from './buoy';
import s from './ocean.module.css';
import css from './fieldguide.module.css';

type Locale = 'en' | 'fr' | 'ht';
type Card = {
  key: string;
  question: string;
  answer: string;
  source: string;
  source_url: string;
  sha256: string;
  digest_scope: string;
  lat: number;
  lon: number;
};
type Data = {
  mode: 'direct' | 'llm' | 'abstained' | 'unavailable';
  selected: string | null;
  facts: Card[];
  warnings: string[];
  snapshot_sha256: string;
};
type Payload = {
  selection: {
    lat: number;
    lon: number;
    station_id: string;
    year: number;
    month: number;
    storm_id: string | null;
    air_year?: number;
    air_month?: number;
  };
  language: Locale;
};
const endpoint = '/api/v1/ocean-ai/field-guide';
const months = {
  en: MONTHS.slice(1),
  fr: 'janvier février mars avril mai juin juillet août septembre octobre novembre décembre'.split(
    ' ',
  ),
  ht: 'janvye fevriye mas avril me jen jiyè out septanm oktòb novanm desanm'.split(' '),
};
const labels = {
  en: {
    heading: 'Explore this location',
    atmosphere: 'Atmosphere',
    includeAir: 'Include atmospheric context',
    hint: 'Choose a question to read a verified archive value.',
    ask: 'Ask the local model to choose a relevant card',
    search: 'Match question',
    none: 'No matching card. Explore the questions below.',
    offline: 'Local model unavailable. Choose a question below.',
    missing: 'No measurements available here.',
    note: 'Historical research only. Check the location and dates for each source.',
  },
  fr: {
    heading: 'Explorer ce lieu',
    atmosphere: 'Atmosphère',
    includeAir: 'Inclure le contexte atmosphérique',
    hint: 'Choisissez une question pour consulter les valeurs des archives.',
    ask: 'Demander au modèle local de choisir une fiche pertinente',
    search: 'Chercher',
    none: 'Aucune fiche correspondante. Consultez les questions ci-dessous.',
    offline: 'Modèle local indisponible. Choisissez une question ci-dessous.',
    missing: 'Aucune mesure disponible ici.',
    note: 'Recherche historique uniquement. Vérifiez le lieu et les dates de chaque source.',
  },
  ht: {
    heading: 'Eksplore zòn sa a',
    atmosphere: 'Atmosfè',
    includeAir: 'Mete enfòmasyon sou atmosfè a',
    hint: 'Chwazi yon kesyon pou gade valè ki nan achiv yo.',
    ask: 'Mande modèl lokal la chwazi yon fich ki gen rapò ak kesyon ou an',
    search: 'Chèche',
    none: 'Pa gen fich ki koresponn. Gade kesyon ki anba yo.',
    offline: 'Modèl lokal la pa disponib. Chwazi yon kesyon ki anba yo.',
    missing: 'Pa gen mezi ki disponib pou zòn sa a.',
    note: 'Pou rechèch istorik sèlman. Verifye kote a ak dat yo pou chak sous.',
  },
};
export function FieldGuide({
  context,
  selection,
  enabled,
}: {
  context: Workspace;
  selection: Selection;
  enabled: boolean;
}) {
  const [language, pick] = useState<Locale>('en');
  const [includeAir, setIncludeAir] = useState(false);
  const { air } = context;
  const payload: Payload = {
    language,
    selection: {
      ...context.location,
      station_id: selection.id,
      year: selection.year,
      month: selection.month,
      storm_id: context.stormId ?? null,
      ...(includeAir ? { air_year: air.year, air_month: air.month } : {}),
    },
  };
  const data = useQuery<Data>({
    queryKey: ['geoantilles', 'field-guide', payload],
    queryFn: ({ signal }) => apiPost<Data>(endpoint, payload, { signal }),
    retry: false,
    staleTime: 300_000,
    refetchOnWindowFocus: false,
  });
  const msg = labels[language];
  return (
    <section className={s.card + ' ' + css.field} aria-label="Archive field guide">
      <div className={s.pad}>
        <div className={css.heading}>
          <div>
            <div className={s.kicker}>GeoAntilles · Field guide</div>
            <h2 lang={language}>{msg.heading}</h2>
          </div>
          <div className={css.lang} role="group" aria-label="Field guide language">
            {(['en', 'fr', 'ht'] as const).map((v) => (
              <button key={v} lang={v} aria-pressed={language === v} onClick={() => pick(v)}>
                {v === 'en' ? 'English' : v === 'fr' ? 'Français' : 'Kreyòl'}
              </button>
            ))}
          </div>
        </div>
        <div className={css.context}>
          <button onClick={() => context.go('Ocean atlas')}>
            <MapPin size={14} aria-hidden />
            {position(context.location)}
          </button>
          <button onClick={() => context.go('Buoy lab')}>
            {selection.id} · {selection.year}-{String(selection.month).padStart(2, '0')}
          </button>
          <button onClick={() => context.go('Storm archive')}>
            {context.stormId || 'Select storm'} →
          </button>
          <button lang={language} onClick={() => context.go('Atmosphere')}>
            {msg.atmosphere} →
          </button>
          <button onClick={() => context.go('Notebook')}>
            <BookMarked size={14} aria-hidden />
            Notebook
          </button>
        </div>
        <label lang={language} className={s.check}>
          <input
            type="checkbox"
            checked={includeAir}
            onChange={(e) => setIncludeAir(e.target.checked)}
          />
          {msg.includeAir} · {months[language][air.month - 1]} {air.year}
        </label>
        {data.data ? (
          <Questions
            key={JSON.stringify(payload)}
            payload={payload}
            enabled={enabled}
            result={data.data}
          />
        ) : (
          <Loading error={data.isError} retry={data.refetch} />
        )}
      </div>
    </section>
  );
}
function Questions({
  result,
  enabled,
  payload,
}: {
  result: Data;
  enabled: boolean;
  payload: Payload;
}) {
  const [active, select] = useState(() =>
    payload.selection.air_year && result.facts.some((fact) => fact.key === 'atmosphere')
      ? 'atmosphere'
      : result.facts[0]?.key,
  );
  const [question, ask] = useState('');
  const [pending, wait] = useState(false);
  const [notice, report] = useState('');
  const msg = labels[payload.language];
  const card = result.facts.find((f) => f.key === active);
  async function lookup() {
    if (pending || question.trim().length < 3) return;
    report('');
    wait(true);
    try {
      const reply = await apiPost<Data>(endpoint, {
        ...payload,
        use_llm: true,
        question: question.trim(),
      });
      if (reply.snapshot_sha256 !== result.snapshot_sha256) throw Error('Source changed');
      if (reply.mode === 'llm' && reply.selected) {
        select(reply.selected);
      } else {
        select('');
        report(reply.mode === 'unavailable' ? msg.offline : msg.none);
      }
    } catch {
      select('');
      report(msg.offline);
    } finally {
      wait(false);
    }
  }
  if (!result.facts.length)
    return (
      <p className={s.note} lang={payload.language}>
        {msg.missing}
      </p>
    );
  return (
    <>
      <div lang={payload.language}>
        {enabled && (
          <form
            className={css.match}
            onSubmit={(e) => {
              e.preventDefault();
              lookup();
            }}
          >
            <label>
              {msg.ask}
              <input
                value={question}
                onChange={(e) => ask(e.target.value)}
                maxLength={300}
                minLength={3}
                required
                disabled={pending}
              />
            </label>
            <button className={s.action} disabled={pending || question.trim().length < 3}>
              <Search size={14} />
              {pending ? '…' : msg.search}
            </button>
          </form>
        )}
        <p className={s.note} role="status">
          {notice || msg.hint}
        </p>
        <div className={css.answers}>
          <div>
            {result.facts.map((f) => (
              <button
                key={f.key}
                disabled={pending}
                aria-pressed={f.key === active}
                onClick={() => {
                  select(f.key);
                  report('');
                }}
              >
                {f.question}
              </button>
            ))}
          </div>
          <div className={css.reading} aria-live="polite">
            {card ? (
              <>
                <div className={s.kicker}>
                  {card.source} · {position(card)}
                </div>
                <h3>{card.question}</h3>
                <p>{card.answer}</p>
                <Source url={card.source_url}>{card.source}</Source>
                <details className={s.details}>
                  <summary>{card.digest_scope} · SHA-256</summary>
                  <code>{card.sha256}</code>
                </details>
              </>
            ) : (
              <p>{msg.hint}</p>
            )}
          </div>
        </div>
        <p className={s.note}>{msg.note}</p>
      </div>
      <details className={s.details}>
        <summary>Source notes and snapshot fingerprint</summary>
        <p className={s.note}>
          Cards use archive values and predefined wording. The optional local model can select a
          card. Its selection may be irrelevant. French and Haitian Creole translations await
          independent review.
        </p>
        <p className={s.note}>
          To compare this fingerprint with a notebook snapshot, use the same location, buoy month,
          storm selection and optional atmospheric month in both views.
        </p>
        {result.warnings.map((w) => (
          <p className={s.note} key={w}>
            {w}
          </p>
        ))}
        <code>{result.snapshot_sha256}</code>
      </details>
    </>
  );
}
