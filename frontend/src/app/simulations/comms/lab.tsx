'use client';

import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Slider } from '@/components/ui/slider';
import { APIError, apiPost } from '@/lib/api-config';

// A late response must never be shown under another experiment's controls.
export function useExperiment<Params extends object, Result>(defaults: Params) {
  const [params, setParams] = useState(defaults);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  function update(change: Partial<Params>) {
    active.current?.abort();
    setParams((current) => ({ ...current, ...change }));
    setPending(false);
    setError(null);
    setResult(null);
  }

  async function run(url: string, body: object = params) {
    active.current?.abort();
    const request = new AbortController();
    active.current = request;
    setPending(true);
    setError(null);
    setResult(null);
    try {
      const response = await apiPost<Result>(url, body, { signal: request.signal });
      if (!request.signal.aborted) setResult(response);
    } catch (err) {
      if (request.signal.aborted) return;
      const detail = err instanceof APIError ? err.data?.detail : undefined;
      setError(typeof detail === 'string' ? detail :
        Array.isArray(detail) ? detail.map((item) => item.msg).join('. ') :
        err instanceof Error ? err.message : 'Unable to run this simulation.');
    } finally {
      if (!request.signal.aborted) setPending(false);
    }
  }

  return { params, update, result, error, pending, run };
}

export function Range({ label, value, min, max, step = 1, unit, onChange }: {
  label: string; value: number; min: number; max: number; step?: number;
  unit?: string; onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Label id={id}>{label}</Label>
        <span className="text-sm tabular-nums whitespace-nowrap">{value} {unit}</span>
      </div>
      <Slider aria-labelledby={id} min={min} max={max} step={step} value={[value]}
        onValueChange={([next]) => onChange(next)} />
    </div>
  );
}

export function Choice({ label, value, options, onChange }: {
  label: string; value: string; options: Record<string, string>; onChange: (next: string) => void;
}) {
  const id = useId();
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger id={id}><SelectValue /></SelectTrigger>
        <SelectContent>
          {Object.entries(options).map(([key, text]) => <SelectItem key={key} value={key}>{text}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  );
}

export function Panel({ title, description, children }: {
  title: string; description?: string; children: ReactNode;
}) {
  return (
    <Card className="min-w-0">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function Metrics({ rows }: { rows: [string, string | number][] }) {
  return (
    <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4">
      {rows.map(([label, value]) => (
        <div key={label} className="space-y-1">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="font-semibold text-lg tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Lab({ title, description, action, onRun, controls, children, error, pending }: {
  title: string; description: string; action: string; onRun: () => void;
  controls: ReactNode; children: ReactNode; error: string | null; pending: boolean;
}) {
  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">{title}</h1>
        <p className="text-muted-foreground">{description}</p>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <Panel title="Configuration">
          <div className="space-y-6">
            {controls}
            <Button onClick={onRun} disabled={pending} className="w-full">
              {pending ? 'Running…' : action}
            </Button>
          </div>
        </Panel>
        <div className="lg:col-span-2 space-y-4 min-w-0" aria-busy={pending}>
          {children || (
            <Card>
              <CardContent className="flex items-center justify-center min-h-64 text-center p-6">
                {error ? <p role="alert" className="text-red-700">{error}</p> :
                  <p role="status" className="text-muted-foreground">
                    {pending ? 'Computing results…' : 'Run the experiment to see results for these settings.'}
                  </p>}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export const plotStyle = { width: '100%', height: '300px' };
export const plotLayout = {
  autosize: true,
  margin: { l: 65, r: 24, t: 20, b: 60 },
  legend: { orientation: 'h', y: -0.25 },
};
