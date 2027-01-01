'use client';

import { useEffect, useRef, useState } from 'react';
import { API_ENDPOINTS, APIError, apiGet, getAuthTokenValue, handleAPIError } from '@/lib/api-config';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';

const states = {
  pending: 'Pending',
  running: 'Running',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

export interface RunStatus {
  run_id: number;
  status: keyof typeof states;
  started_at: string | null;
  completed_at: string | null;
  task_status?: string;
  progress?: string | null;
  percent_complete?: number | null;
  summary_metrics?: Record<string, unknown>;
  error_message?: string;
}

interface SimulationStatusMonitorProps {
  orgId: string;
  projectId: string;
  missionId: string;
  simulationRunId: number;
  onStatus?: (status: RunStatus) => void;
}

// The API stores naive UTC datetimes. Respect explicit offsets if supplied.
function localTime(value: string) {
  const instant = new Date(/(Z|[+-]\d\d:\d\d)$/i.test(value) ? value : value + 'Z');
  return Number.isNaN(instant.getTime()) ? 'Unavailable' : instant.toLocaleString();
}

export function SimulationStatusMonitor({
  orgId, projectId, missionId, simulationRunId, onStatus,
}: SimulationStatusMonitorProps) {
  const mission = API_ENDPOINTS.MISSIONS.GET(
    encodeURIComponent(orgId), encodeURIComponent(projectId), encodeURIComponent(missionId),
  );
  const url = `${mission}/runs/${simulationRunId}/status`;
  return <RunMonitor key={url} url={url} runId={simulationRunId} onStatus={onStatus} />;
}

function RunMonitor({ url, runId, onStatus }: {
  url: string;
  runId: number;
  onStatus?: (status: RunStatus) => void;
}) {
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [error, setError] = useState('');
  const [checked, setChecked] = useState<Date | null>(null);
  const [retry, setRetry] = useState(0);
  const notify = useRef(onStatus);
  useEffect(() => { notify.current = onStatus; }, [onStatus]);

  useEffect(() => {
    let disposed = false;
    let request: AbortController | undefined;
    let next: number | undefined;
    let deadline: number | undefined;
    let delay = 3000;

    async function poll() {
      if (disposed) return;
      if (!getAuthTokenValue()) {
        setStatus(null);
        setError('Sign in to check this run.');
        return;
      }

      // Schedule the next check only after this response. Slow workers must
      // never leave concurrent requests or older replies racing newer ones.
      const controller = new AbortController();
      request = controller;
      deadline = window.setTimeout(() => controller.abort(), 15000);
      let result: RunStatus;
      try {
        result = await apiGet<RunStatus>(url, { signal: controller.signal, cache: 'no-store' });
      } catch (err) {
        if (disposed) return;
        const detail = controller.signal.aborted ? 'Status check timed out.' : handleAPIError(err);
        if (err instanceof APIError && err.status < 500 && ![408, 429].includes(err.status)) {
          setStatus(null);
          setError(err.status === 401 ? 'Sign in again to check this run.' : detail);
          return;
        }
        setError(`${detail} Retrying in ${delay / 1000} seconds.`);
        next = window.setTimeout(poll, delay);
        delay = Math.min(delay * 2, 30000);
        return;
      } finally {
        window.clearTimeout(deadline);
        request = undefined;
      }

      if (disposed) return;
      if (result?.run_id !== runId || !Object.prototype.hasOwnProperty.call(states, result.status)) {
        setStatus(null);
        setError('The server returned an unexpected run status.');
        return;
      }
      setStatus(result);
      setError('');
      setChecked(new Date());
      delay = 3000;
      if (result.status === 'running' || result.status === 'pending') {
        next = window.setTimeout(poll, delay);
      }
      notify.current?.(result);
    }

    setError('');
    void poll();
    return () => {
      disposed = true;
      window.clearTimeout(next);
      window.clearTimeout(deadline);
      request?.abort();
    };
  }, [url, runId, retry]);

  const active = status?.status === 'pending' || status?.status === 'running';
  const percent = status?.percent_complete;
  const hasPercent = typeof percent === 'number' && percent >= 0 && percent <= 100;
  const badge = status?.status === 'completed' ? 'bg-emerald-50 text-emerald-700'
    : status?.status === 'failed' ? 'bg-red-50 text-red-700' : 'bg-accent-soft text-accent';

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-3" aria-live="polite">
          Run #{runId}
          {status && <Badge className={badge}>{states[status.status]}</Badge>}
        </CardTitle>
        <CardDescription>
          {error ? 'Status update unavailable.' : active ? 'Checking every 3 seconds.'
            : status ? 'Monitoring finished.' : 'Checking run status…'}
          {checked && status && ` Last checked at ${checked.toLocaleTimeString()}.`}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {error && (
          <div className="flex flex-wrap items-center gap-3">
            <p role="alert" className="min-w-0 break-words text-red-700">{error}</p>
            <Button variant="outline" size="sm" onClick={() => setRetry(value => value + 1)}>Retry now</Button>
          </div>
        )}
        {active && status && (
          <div className="space-y-2 text-ink-body">
            {status.task_status && <p>Worker status · {status.task_status}</p>}
            {hasPercent && (
              <>
                <p>Progress · {percent.toFixed(1)}%</p>
                <Progress value={percent} aria-label="Simulation progress" className="h-2" />
              </>
            )}
            {status.progress && <p>{status.progress}</p>}
            {!hasPercent && !status.progress && (
              <p>{status.status === 'pending' ? 'Waiting for a worker.' : 'The worker has not reported a percentage.'}</p>
            )}
          </div>
        )}
        {(status?.started_at || status?.completed_at) && (
          <dl className="grid gap-3 sm:grid-cols-2">
            {status.started_at && <div><dt className="text-ink-muted">Started</dt><dd>{localTime(status.started_at)}</dd></div>}
            {status.completed_at && <div><dt className="text-ink-muted">Finished</dt><dd>{localTime(status.completed_at)}</dd></div>}
          </dl>
        )}
        {status?.error_message && <p role="alert" className="break-words text-red-700">{status.error_message}</p>}
      </CardContent>
    </Card>
  );
}
