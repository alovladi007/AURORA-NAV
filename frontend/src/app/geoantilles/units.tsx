'use client';
import { useState } from 'react';
import { apiPost } from '@/lib/api-config';
import { BASE, count, show, useOcean } from './data';
import { Loading, Source } from './chart';
import s from './ocean.module.css';

type Results = {
  examples: number;
  accuracy: number;
  macro_recall: number;
  top1: number;
  top3: number;
  unseen_labels: number;
};
type Example = { name: string; url: string; unit: string; lexical: string[]; qwen: string[] };
type Report = {
  records: number;
  distinct_units: number;
  classes: number;
  splits: { train: number; validation: number; test: number };
  encoder: { id: string };
  encoder_configured: boolean;
  models: Record<'qwen' | 'lexical', { test: Results }>;
  held_out: Example[];
  majority: { correct: number; unit: string };
};
type Guess = {
  name: string;
  reference: { name: string; unit: string; url: string } | null;
  lexical: string[];
  qwen: string[];
  encoder: string;
  notice: string;
};
export function UnitLab() {
  const { data, refetch, isError } = useOcean<Report>('ocean-ai/units');
  const [term, rename] = useState('sea_water_pressure');
  const [mode, setMode] = useState(false);
  const [guess, answer] = useState<Guess | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState(false);
  const [i, choose] = useState(0);
  const [wrongOnly, filter] = useState(false);
  async function inspect() {
    setBusy(true);
    fail(false);
    answer(null);
    try {
      answer(
        await apiPost<Guess>('/api/v1/ocean-ai/units', { name: term.trim(), use_encoder: mode }),
      );
    } catch {
      fail(true);
    } finally {
      setBusy(false);
    }
  }
  if (!data) return <Loading error={isError} retry={refetch} />;
  const all = data.held_out.filter((e) => !wrongOnly || e.qwen[0] !== e.unit);
  const item = all[i];
  return (
    <article className={s.card} style={{ marginTop: 18 }}>
      <div className={s.pad}>
        <div className={s.kicker}>Ocean AI · variable metadata</div>
        <h2>Can a name predict a unit?</h2>
        <p className={s.note}>
          Compare two classifiers trained on {count(data.splits.train)} CF variable names. One reads
          words and word pairs. The other uses frozen Qwen representations and a fitted output
          layer. Neither receives the definition or unit as input.
        </p>
        <div className={s.twins}>
          <div>
            <h3>Held-out benchmark</h3>
            <div className={s.tableWrap}>
              <table>
                <thead>
                  <tr>
                    <th>Input</th>
                    <th>Top 1</th>
                    <th>Top 3</th>
                    <th>Macro recall</th>
                  </tr>
                </thead>
                <tbody>
                  {(['lexical', 'qwen'] as const).map((k) => {
                    const row = data.models[k].test;
                    return (
                      <tr key={k}>
                        <td>{k === 'qwen' ? 'Qwen' : 'Words'}</td>
                        <td>
                          {row.top1} / {row.examples}
                        </td>
                        <td>
                          {row.top3} / {row.examples}
                        </td>
                        <td>{show(row.macro_recall * 100, 1, '%')}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className={s.note}>
              The most frequent training unit, {data.majority.unit}, matches {data.majority.correct}{' '}
              test names. {data.models.qwen.test.unseen_labels} test names use units absent from
              training and count as errors. Macro recall gives each test unit equal weight.
            </p>
            <label className={s.check}>
              <input
                type="checkbox"
                checked={wrongOnly}
                onChange={(e) => {
                  choose(0);
                  filter(e.target.checked);
                }}
              />{' '}
              Review Qwen classifier errors only
            </label>
            {item && (
              <>
                <label>
                  Test variable
                  <select value={i} onChange={(e) => choose(+e.target.value)}>
                    {all.map((row, n) => (
                      <option key={row.name} value={n}>
                        {row.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div className={s.answer}>
                  <Source url={item.url}>Published unit · {item.unit}</Source>
                  <p>Word model · {item.lexical.join(' / ')}</p>
                  <p>Qwen classifier · {item.qwen.join(' / ')}</p>
                </div>
              </>
            )}
          </div>
          <div>
            <h3>Check a variable name</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                inspect();
              }}
            >
              <label>
                Standard name or descriptive words
                <input
                  minLength={2}
                  maxLength={180}
                  required
                  value={term}
                  onChange={(e) => {
                    answer(null);
                    rename(e.target.value);
                  }}
                />
              </label>
              {data.encoder_configured && (
                <label className={s.check}>
                  <input
                    type="checkbox"
                    checked={mode}
                    onChange={(e) => setMode(e.target.checked)}
                  />{' '}
                  Use local Qwen encoder
                </label>
              )}
              <button disabled={busy || term.trim().length < 2} className={s.action}>
                {busy ? 'Checking…' : 'Check units'}
              </button>
            </form>
            {error && (
              <div role="alert" className={s.notice}>
                Could not check this name. Try a standard name from the table.
              </div>
            )}
            {guess && (
              <div className={s.answer} role="status">
                {guess.reference ? (
                  <Source url={guess.reference.url}>
                    Published canonical unit · {guess.reference.unit}
                  </Source>
                ) : (
                  <p>No exact match in this CF subset.</p>
                )}
                <p>Word model · {guess.lexical.join(' / ') || 'No matching features'}</p>
                {guess.encoder !== 'disabled' && (
                  <p>Qwen classifier · {guess.qwen.join(' / ') || 'Encoder unavailable'}</p>
                )}
                <p className={s.note}>{guess.notice}</p>
              </div>
            )}
            <p className={s.note}>
              The held-out predictions are stored with the experiment. New Qwen predictions require
              the same local encoder. Use the published CF definition for analysis.
            </p>
            <Source url={BASE + 'ocean-ai/units'}>Experiment report and fingerprints</Source>
          </div>
        </div>
      </div>
    </article>
  );
}
