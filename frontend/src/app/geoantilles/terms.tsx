'use client';
import { useState } from 'react';
import { Languages } from 'lucide-react';
import { Source, Loading } from './chart';
import { useOcean } from './data';
import s from './ocean.module.css';

type Term = {
  id: string;
  en: string;
  fr: string;
  ht: string;
  title: string;
  source: string;
  url: string;
  excerpt: string;
};
const normalized = (text: string) =>
  text
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase()
    .replace(/[-_]+/g, ' ');
export function Terms() {
  const { data: terms, isError, refetch } = useOcean<Term[]>('ocean-ai/terms');
  const [q, setQ] = useState('');
  if (!terms) return <Loading error={isError} retry={refetch} />;
  const shown = terms.filter((t) =>
    [t.en, t.fr, t.ht, t.title].some((v) => normalized(v).includes(normalized(q.trim()))),
  );
  return (
    <article className={s.card}>
      <div className={s.pad}>
        <div className={s.kicker}>English · Français · Kreyòl ayisyen</div>
        <h2 className={s.termHead}>
          <Languages size={25} aria-hidden /> Ocean terminology
        </h2>
        <p className={s.note}>
          Choose a concept to see the original English passage and its source. The French and
          Haitian Creole labels are a starter vocabulary pending educator review.
        </p>
        <div className={s.filterBar}>
          <label>
            Find a term
            <input
              placeholder="e.g. thermocline"
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              maxLength={120}
            />
          </label>
          <span role="status">
            {shown.length} of {terms.length} concepts
          </span>
        </div>
        <div className={s.terms}>
          <div className={s.labels}>
            <b>English</b>
            <b>Français</b>
            <b>Kreyòl</b>
          </div>
          {shown.map((t) => (
            <details key={t.id}>
              <summary>
                <strong>{t.en}</strong>
                <span lang="fr">{t.fr}</span>
                <span lang="ht">{t.ht}</span>
              </summary>
              <div>
                <p>{t.excerpt}</p>
                <Source url={t.url}>
                  {t.source} · {t.title}
                </Source>
              </div>
            </details>
          ))}
          {shown.length === 0 && (
            <p className={s.notice}>No matching label. Try a shorter phrase.</p>
          )}
        </div>
      </div>
    </article>
  );
}
