'use client';
import { useState } from 'react';
import { ArrowUpRight, BookOpen } from 'lucide-react';
import { apiPost } from '@/lib/api-config';
import { BASE, count, show, useOcean } from './data';
import { Terms } from './terms';
import { FieldGuide } from './fieldguide';
import type { Workspace } from './atlas';
import type { Selection } from './buoy';
import { UnitLab } from './units';
import { Metric, Source, Loading } from './chart';
import s from './ocean.module.css';

type Status = {
  name: string;
  documents: number;
  passages: number;
  tokens: number;
  example_questions: string[];
  llm_enabled: boolean;
  model: Checkpoint;
  comparison: Checkpoint;
};
type Checkpoint = {
  name: string;
  parameters: number;
  train_tokens: number;
  validation_tokens: number;
  test_tokens: number;
  test_perplexity: number;
  test_baseline_perplexity: number;
  best_epoch: number;
  weights_sha256: string;
};
type Answer = {
  answer: string;
  abstained: boolean;
  mode: 'extractive' | 'llm' | 'abstained';
  notice: string | null;
  citations: { id: string; title: string; url: string; source: string; excerpt: string }[];
};
type Prediction = {
  predictions: { token: string; probability: number }[];
  context_tokens: number;
  truncated: boolean;
};
export function AssistantPanel({
  context,
  selection,
}: {
  context: Workspace;
  selection: Selection;
}) {
  const { data, isError, refetch } = useOcean<Status>('ocean-ai/status');
  const [question, setQuestion] = useState('How does temperature affect sound in the ocean?');
  const [prompt, setPrompt] = useState('The temperature of the ocean');
  const [choice, setChoice] = useState<'compact' | 'wide'>('compact');
  const [select, setSelect] = useState(false);
  const [result, answer] = useState<(Answer & { asked: string }) | null>(null);
  const [model, inspect] = useState<Prediction | null>(null);
  const [pending, wait] = useState<'answer' | 'model' | null>(null);
  const [error, report] = useState('');
  async function search(q: string) {
    wait('answer');
    setQuestion(q);
    report('');
    answer(null);
    try {
      const data = await apiPost<Answer>('/api/v1/ocean-ai/ask', {
        question: q.trim(),
        use_llm: select,
      });
      answer({ ...data, asked: q.trim() });
    } catch {
      report('The evidence service did not respond. Please try again.');
    } finally {
      wait(null);
    }
  }
  async function predict() {
    wait('model');
    report('');
    inspect(null);
    try {
      inspect(
        await apiPost<Prediction>('/api/v1/ocean-ai/predict', {
          text: prompt.trim(),
          checkpoint: choice,
        }),
      );
    } catch {
      report('The local model could not load. Check the packaged weights and try again.');
    } finally {
      wait(null);
    }
  }
  if (!data) return <Loading error={isError} retry={refetch} />;
  const selected = choice === 'compact' ? data.model : data.comparison;
  return (
    <>
      <div className={s.split}>
        <article className={s.card}>
          <div className={s.pad}>
            <div className={s.kicker}>Ocean science library</div>
            <h2>Ask the archive</h2>
            <p className={s.note}>
              Search {count(data.passages)} passages from NOAA Ocean Facts and the CF Standard Name
              Table. Answers quote the original evidence in English.
            </p>
            <form
              className={s.ask}
              onSubmit={(e) => {
                e.preventDefault();
                search(question);
              }}
            >
              <textarea
                aria-label="Ocean science question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                minLength={3}
                maxLength={400}
                rows={3}
                required
              />
              <div>
                <span>{question.length} / 400</span>
                <button className={s.action} disabled={!!pending || question.trim().length < 3}>
                  {pending === 'answer' ? 'Searching…' : 'Find evidence'} <ArrowUpRight size={16} />
                </button>
              </div>
            </form>
            {data.llm_enabled && (
              <label className={s.check}>
                <input
                  type="checkbox"
                  checked={select}
                  onChange={(e) => setSelect(e.target.checked)}
                />{' '}
                Let the configured local LLM select a source
              </label>
            )}
            {error && (
              <p role="alert" className={s.notice}>
                {error}
              </p>
            )}
            <div aria-live="polite">
              {result && (
                <div className={s.answer}>
                  <div className={s.kicker}>
                    {result.mode === 'llm'
                      ? 'LLM-selected source'
                      : result.abstained
                        ? 'Insufficient evidence'
                        : 'Retrieved passage'}
                  </div>
                  <h3>{result.asked}</h3>
                  <p>{result.answer}</p>
                  {result.citations.length > 0 && (
                    <Source url={result.citations[0].url}>
                      {result.citations[0].source} · {result.citations[0].title}
                    </Source>
                  )}
                  {result.notice && <p className={s.note}>{result.notice}</p>}
                  {result.citations.slice(1).map((c) => (
                    <details key={c.id + c.excerpt}>
                      <summary>{c.title}</summary>
                      <p>{c.excerpt}</p>
                      <Source url={c.url}>{c.source}</Source>
                    </details>
                  ))}
                </div>
              )}
            </div>
            <div className={s.divider} />
            <div className={s.kicker}>Try a question</div>
            {[
              ...data.example_questions,
              'Kisa yon tèmoklin?',
              'Qu’est-ce que la thermocline ?',
            ].map((q) => (
              <button className={s.prompt} key={q} disabled={!!pending} onClick={() => search(q)}>
                <BookOpen size={14} />
                {q}
              </button>
            ))}
            <p className={s.note}>
              Selected French and Haitian Creole terms are supported. Verify the source before
              drawing conclusions.
            </p>
            <Source url={BASE + 'ocean-ai/sources'}>
              Source catalog · {count(data.documents)} documents
            </Source>
          </div>
        </article>
        <aside className={s.card}>
          <div className={s.pad}>
            <div className={s.kicker}>Model lab</div>
            <h3>{selected.name}</h3>
            <p className={s.note}>
              This decoder predicts the next token. The question service retrieves published
              passages separately.
            </p>
            <label>
              Experimental checkpoint
              <select
                value={choice}
                disabled={!!pending}
                onChange={(e) => {
                  setChoice(e.target.value as 'compact' | 'wide');
                  inspect(null);
                }}
              >
                <option value="compact">Compact · 2 layers · 64 tokens</option>
                <option value="wide">Wide · 5 layers · 128 tokens</option>
              </select>
            </label>
            <div className={s.stats}>
              <Metric name="Parameters" value={count(selected.parameters)} />
              <Metric name="Training tokens" value={count(selected.train_tokens)} />
              <Metric name="Test perplexity" value={show(selected.test_perplexity, 2)} />
              <Metric name="Unigram baseline" value={show(selected.test_baseline_perplexity, 2)} />
            </div>
            <p className={s.note}>
              Lower perplexity indicates better prediction on these {count(selected.test_tokens)}{' '}
              held-out tokens. It does not measure factual accuracy.
            </p>
            <p className={s.note}>
              The compact checkpoint scored better on validation. Both were trained on the same
              document split.
            </p>
            <div className={s.divider} />
            <form
              onSubmit={(e) => {
                e.preventDefault();
                predict();
              }}
            >
              <label>
                Text prefix
                <input
                  value={prompt}
                  onChange={(e) => {
                    setPrompt(e.target.value);
                    inspect(null);
                  }}
                  minLength={1}
                  maxLength={400}
                />
              </label>
              <button className={s.link} disabled={!!pending || !prompt.trim()}>
                {pending === 'model' ? 'Computing…' : 'Inspect predictions →'}
              </button>
            </form>
            {model && (
              <div className={s.tokens}>
                {model.predictions.map((p) => (
                  <div key={p.token}>
                    <code>{p.token}</code>
                    <span>
                      <i style={{ width: p.probability * 100 + '%' }} />
                    </span>
                    <b>{show(p.probability * 100, 1, '%')}</b>
                  </div>
                ))}
                <p className={s.note}>
                  Top five tokens, using {model.context_tokens} tokens of context.{' '}
                  {model.truncated ? 'Input truncated to the model window.' : ''}
                </p>
              </div>
            )}
            <details className={s.details}>
              <summary>Checkpoint fingerprint</summary>
              <code>{selected.weights_sha256}</code>
            </details>
          </div>
        </aside>
      </div>
      <FieldGuide context={context} selection={selection} enabled={data.llm_enabled} />
      <div style={{ marginTop: 18 }}>
        <Terms />
      </div>
      <UnitLab />
    </>
  );
}
