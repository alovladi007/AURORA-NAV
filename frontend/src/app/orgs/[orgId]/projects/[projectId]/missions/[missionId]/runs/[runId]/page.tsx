'use client';

import React, { useEffect, useRef, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Download, CheckCircle, XCircle, Activity, Clock } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { API_ENDPOINTS, apiGet, apiPost, getAuthTokenValue, handleAPIError } from '@/lib/api-config';
import Plot from '@/components/PlotlyChart';

const extensions = { json: 'json', csv: 'csv', matlab: 'mat', hdf5: 'h5' };
type ExportFormat = keyof typeof extensions;

interface ExportStatus {
  status: 'pending' | 'completed' | 'failed';
  export_format: ExportFormat | null;
}

interface RunResults {
  run_id: number;
  status: string;
  simulation_type: string;
  summary_metrics: Record<string, any>;
  parameters: Record<string, any>;
  results?: any;
  results_error?: string;
  export_formats: ExportFormat[];
  can_cancel: boolean;
}

export default function RunResultsPage() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const projectId = params.projectId as string;
  const missionId = params.missionId as string;
  const runId = params.runId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [data, setData] = useState<RunResults | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  const [exportMessage, setExportMessage] = useState('');
  const [actionError, setActionError] = useState('');
  const actionRequest = useRef<AbortController | null>(null);
  const polling = useRef<AbortController | null>(null);

  const basePath = `${API_ENDPOINTS.ORGANIZATIONS.GET(orgId)}/projects/${projectId}/missions/${missionId}/runs/${runId}`;

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) {
      router.push('/login');
      return;
    }

    const controller = new AbortController();
    const { signal } = controller;
    polling.current = controller;
    let timeout: number | undefined;
    setIsLoading(true);
    setData(null);
    setError(null);
    setExporting(false);
    setCancelling(false);
    setActionError('');
    setExportMessage('');

    async function fetchResults() {
      if (signal.aborted) return;
      try {
        const run = await apiGet<RunResults>(`${basePath}/results`, { signal });
        if (signal.aborted) return;
        setData(run);
        if (run.status === 'pending' || run.status === 'running') {
          timeout = window.setTimeout(fetchResults, 3000);
        }
      } catch (err) {
        if (!signal.aborted) setError(handleAPIError(err));
      } finally {
        if (!signal.aborted) setIsLoading(false);
      }
    }

    void fetchResults();
    return () => {
      controller.abort();
      actionRequest.current?.abort();
      window.clearTimeout(timeout);
    };
  }, [basePath, isAuthenticated, authLoading, router]);

  const handleCancel = async () => {
    if (!data?.can_cancel || !window.confirm(`Cancel run #${data.run_id}? This cannot be undone.`)) return;
    actionRequest.current?.abort();
    const controller = new AbortController();
    const { signal } = controller;
    actionRequest.current = controller;
    setCancelling(true);
    setActionError('');
    try {
      await apiPost(`${basePath}/cancel`, {}, { signal });
      if (!signal.aborted) {
        polling.current?.abort();
        setData(run => run ? { ...run, status: 'cancelled', can_cancel: false } : null);
      }
    } catch (err) {
      if (!signal.aborted) setActionError(handleAPIError(err));
    } finally {
      if (!signal.aborted) setCancelling(false);
    }
  };

  const handleExport = async (format: ExportFormat) => {
    actionRequest.current?.abort();
    const controller = new AbortController();
    const { signal } = controller;
    actionRequest.current = controller;
    setExporting(true);
    setActionError('');
    setExportMessage(`Preparing ${format.toUpperCase()} export…`);
    try {
      const job = await apiPost<{ task_id: string }>(
        `${basePath}/export`, { export_format: format }, { signal },
      );
      const jobUrl = `${basePath}/exports/${encodeURIComponent(job.task_id)}`;
      const deadline = Date.now() + 10 * 60 * 1000;
      while (!signal.aborted) {
        const progress = await apiGet<ExportStatus>(jobUrl, { signal, cache: 'no-store' });
        if (progress.status === 'failed') throw new Error('The worker could not prepare this file.');
        if (progress.status === 'completed') {
          if (progress.export_format !== format) throw new Error('The returned file format was unexpected.');
          break;
        }
        if (Date.now() >= deadline) throw new Error('The export timed out. Please try again.');
        await new Promise(resolve => window.setTimeout(resolve, 2000));
      }
      if (signal.aborted) return;

      // apiGet decodes JSON. Fetch binary data with the same bearer credential.
      const token = getAuthTokenValue();
      if (!token) throw new Error('Sign in again to download the file.');
      setExportMessage('Downloading file…');
      const response = await fetch(`${jobUrl}/download`, {
        signal, cache: 'no-store', redirect: 'error',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(detail?.detail || 'The download is unavailable.');
      }
      const file = await response.blob();
      if (signal.aborted) return;
      const link = document.createElement('a');
      link.href = URL.createObjectURL(file);
      link.download = `simulation-${runId}.${extensions[format]}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
      setExportMessage(`Download started for ${link.download}`);
    } catch (err) {
      if (!signal.aborted) {
        setExportMessage('');
        setActionError(handleAPIError(err));
      }
    } finally {
      if (!signal.aborted) setExporting(false);
    }
  };

  if (authLoading || !isAuthenticated || isLoading) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent"></div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <h3 className="text-lg font-medium mb-2">Error Loading Results</h3>
            <p className="text-ink-muted mb-4">{error || 'Run not found'}</p>
            <Button onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/missions/${missionId}`)}>
              Back to Mission
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const results = data.results;

  // Build trajectory chart data if available
  const trajectoryTraces: any[] = [];
  if (results?.true_trajectory) {
    const t = results.true_trajectory;
    trajectoryTraces.push({
      x: t.map((s: any) => s.position[1]), // East
      y: t.map((s: any) => s.position[0]), // North
      type: 'scatter', mode: 'lines', name: 'True', line: { color: '#10b981', width: 3 },
    });
  }
  if (results?.ins_trajectory) {
    const t = results.ins_trajectory;
    trajectoryTraces.push({
      x: t.map((s: any) => s.position[1]),
      y: t.map((s: any) => s.position[0]),
      type: 'scatter', mode: 'lines', name: 'INS-only (drift)', line: { color: '#ef4444', width: 2, dash: 'dot' },
    });
  }
  if (results?.aided_trajectory) {
    const t = results.aided_trajectory;
    trajectoryTraces.push({
      x: t.map((s: any) => s.position[1]),
      y: t.map((s: any) => s.position[0]),
      type: 'scatter', mode: 'lines', name: 'DVL-aided', line: { color: '#2563eb', width: 2 },
    });
  }
  if (results?.ekf_trajectory) {
    const t = results.ekf_trajectory;
    trajectoryTraces.push({
      x: t.map((s: any) => s.position[1]),
      y: t.map((s: any) => s.position[0]),
      type: 'scatter', mode: 'lines', name: 'EKF Fused', line: { color: '#3b82f6', width: 2 },
    });
  }

  // Error-over-time chart
  const errorTraces: any[] = [];
  const insErrors = results?.errors?.ins_horizontal_error_m ?? results?.errors?.horizontal_errors;
  if (insErrors) {
    errorTraces.push({
      y: insErrors,
      type: 'scatter', mode: 'lines', name: 'INS error', line: { color: '#ef4444' },
    });
  }
  if (results?.errors?.ekf_horizontal_error_m) {
    errorTraces.push({
      y: results.errors.ekf_horizontal_error_m,
      type: 'scatter', mode: 'lines', name: 'EKF error', line: { color: '#3b82f6' },
    });
  }

  const statusBadge = () => {
    switch (data.status) {
      case 'completed': return <Badge className="bg-emerald-50 text-emerald-700 border border-emerald-200"><CheckCircle className="h-3 w-3 mr-1" />completed</Badge>;
      case 'running': return <Badge className="bg-accent-soft text-accent border border-rule"><Activity className="h-3 w-3 mr-1" />running</Badge>;
      case 'failed': return <Badge className="bg-red-50 text-red-700 border border-red-200"><XCircle className="h-3 w-3 mr-1" />failed</Badge>;
      default: return <Badge className="bg-amber-50 text-amber-700 border border-amber-200"><Clock className="h-3 w-3 mr-1" />{data.status}</Badge>;
    }
  };

  const metrics = data.summary_metrics || {};

  return (
    <div className="min-h-screen bg-paper">
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/projects/${projectId}/missions/${missionId}`} className="text-ink-muted hover:text-ink-body">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="text-2xl font-bold text-ink">Run #{data.run_id}</h1>
                {statusBadge()}
              </div>
              <p className="text-ink-body">
                {data.parameters?.simulation_type || data.simulation_type}
              </p>
            </div>
            {data.can_cancel && (
              <Button variant="outline" disabled={cancelling} onClick={handleCancel}>
                {cancelling ? 'Cancelling…' : 'Cancel run'}
              </Button>
            )}
            {data.status === 'completed' && results && (
              <div className="flex flex-wrap items-center gap-2">
                {data.export_formats.map(format => (
                  <Button key={format} variant="outline" disabled={exporting} onClick={() => handleExport(format)}>
                    <Download className="mr-2 h-4 w-4" /> {format.toUpperCase()}
                  </Button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {exportMessage && <p role="status" className="text-sm text-ink-body">{exportMessage}</p>}
        {actionError && <p role="alert" className="text-sm text-red-700">{actionError}</p>}
        {data.status === 'cancelled' && (
          <p role="status" className="text-sm text-ink-body">This run was cancelled. No results were published.</p>
        )}
        {(data.status === 'pending' || data.status === 'running') && (
          <p role="status" className="text-sm text-ink-body">
            Results will appear here automatically when the simulation finishes.
          </p>
        )}
        {/* Summary metrics */}
        {Object.keys(metrics).length > 0 && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {Object.entries(metrics)
              .filter(([, v]) => typeof v === 'number')
              .slice(0, 8)
              .map(([key, value]) => (
                <Card key={key}>
                  <CardContent className="p-4">
                    <div className="text-xs text-muted-foreground">{key.replace(/_/g, ' ')}</div>
                    <div className="text-xl font-bold">
                      {typeof value === 'number' ? (value as number).toFixed(2) : String(value)}
                    </div>
                  </CardContent>
                </Card>
              ))}
          </div>
        )}

        {data.results_error && (
          <Card>
            <CardContent className="p-4 text-sm text-amber-700">
              {data.results_error} — showing summary metrics only.
            </CardContent>
          </Card>
        )}

        {/* Trajectory chart */}
        {trajectoryTraces.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Trajectory Comparison</CardTitle>
              <CardDescription>True vs estimated vehicle path (North-East plane)</CardDescription>
            </CardHeader>
            <CardContent>
              <Plot
                data={trajectoryTraces}
                layout={{
                  autosize: true,
                  xaxis: { title: 'East (m)' },
                  yaxis: { title: 'North (m)', scaleanchor: 'x' },
                  margin: { l: 60, r: 30, t: 20, b: 50 },
                  legend: { orientation: 'h', y: -0.15 },
                  paper_bgcolor: 'transparent',
                  plot_bgcolor: 'transparent',
                }}
                useResizeHandler
                style={{ width: '100%', height: '450px' }}
                config={{ displayModeBar: false }}
              />
            </CardContent>
          </Card>
        )}

        {/* Error-over-time chart */}
        {errorTraces.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Horizontal Position Error</CardTitle>
              <CardDescription>Horizontal error at each recorded time step</CardDescription>
            </CardHeader>
            <CardContent>
              <Plot
                data={errorTraces}
                layout={{
                  autosize: true,
                  xaxis: { title: 'Time step' },
                  yaxis: { title: 'Error (m)' },
                  margin: { l: 60, r: 30, t: 20, b: 50 },
                  legend: { orientation: 'h', y: -0.2 },
                  paper_bgcolor: 'transparent',
                  plot_bgcolor: 'transparent',
                }}
                useResizeHandler
                style={{ width: '100%', height: '350px' }}
                config={{ displayModeBar: false }}
              />
            </CardContent>
          </Card>
        )}

        {/* Raw metrics fallback */}
        {trajectoryTraces.length === 0 && Object.keys(metrics).length > 0 && (
          <Card>
            <CardHeader><CardTitle>Result Metrics</CardTitle></CardHeader>
            <CardContent>
              <pre className="text-xs bg-paper-alt rounded p-3 overflow-auto">
                {JSON.stringify(metrics, null, 2)}
              </pre>
            </CardContent>
          </Card>
        )}

        {data.status === 'failed' && (
          <Card>
            <CardContent className="p-6 text-center text-red-700">
              This simulation run failed. Check the mission page or audit log for details.
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
