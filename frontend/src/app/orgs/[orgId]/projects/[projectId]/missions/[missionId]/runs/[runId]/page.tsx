'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Download, CheckCircle, XCircle, Activity, Clock } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, apiPost, handleAPIError } from '@/lib/api-config';
import Plot from '@/components/PlotlyChart';

interface RunResults {
  run_id: number;
  status: string;
  simulation_type: string;
  summary_metrics: Record<string, any>;
  parameters: Record<string, any>;
  results?: any;
  results_error?: string;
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

  const basePath = `/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}/runs/${runId}`;

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated) fetchResults();
  }, [orgId, projectId, missionId, runId, isAuthenticated, authLoading]);

  const fetchResults = async () => {
    try {
      const d = await apiGet<RunResults>(`${basePath}/results`);
      setData(d);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  const handleExport = async (format: string) => {
    setExporting(true);
    try {
      await apiPost(`${basePath}/export`, { export_format: format });
      alert(`Export to ${format.toUpperCase()} queued. Check downloads when ready.`);
    } catch (err) {
      alert(`Export failed: ${handleAPIError(err)}`);
    } finally {
      setExporting(false);
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <h3 className="text-lg font-medium mb-2">Error Loading Results</h3>
            <p className="text-slate-500 mb-4">{error || 'Run not found'}</p>
            <Button onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/missions/${missionId}`)}>
              Back to Mission
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const results = data.results;
  const isFusion = data.simulation_type === 'single' &&
    (data.parameters?.simulation_type === 'full_fusion' || results?.type === 'full_fusion');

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
  if (results?.errors?.ins_horizontal_error_m) {
    errorTraces.push({
      y: results.errors.ins_horizontal_error_m,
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
      case 'completed': return <Badge className="bg-green-500/10 text-green-500"><CheckCircle className="h-3 w-3 mr-1" />completed</Badge>;
      case 'running': return <Badge className="bg-blue-500/10 text-blue-500"><Activity className="h-3 w-3 mr-1" />running</Badge>;
      case 'failed': return <Badge className="bg-red-500/10 text-red-500"><XCircle className="h-3 w-3 mr-1" />failed</Badge>;
      default: return <Badge className="bg-yellow-500/10 text-yellow-500"><Clock className="h-3 w-3 mr-1" />{data.status}</Badge>;
    }
  };

  const metrics = data.summary_metrics || {};

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-900">
      <div className="bg-white dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/projects/${projectId}/missions/${missionId}`} className="text-slate-500 hover:text-slate-700 dark:hover:text-slate-300">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Run #{data.run_id}</h1>
                {statusBadge()}
              </div>
              <p className="text-slate-600 dark:text-slate-400">
                {data.parameters?.simulation_type || data.simulation_type}
              </p>
            </div>
            {data.status === 'completed' && (
              <div className="flex items-center gap-2">
                <Button variant="outline" disabled={exporting} onClick={() => handleExport('json')}>
                  <Download className="mr-2 h-4 w-4" /> JSON
                </Button>
                <Button variant="outline" disabled={exporting} onClick={() => handleExport('csv')}>
                  <Download className="mr-2 h-4 w-4" /> CSV
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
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
            <CardContent className="p-4 text-sm text-yellow-600 dark:text-yellow-400">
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
              <CardDescription>Error growth over the mission — fusion bounds INS drift</CardDescription>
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
              <pre className="text-xs bg-slate-100 dark:bg-slate-800 rounded p-3 overflow-auto">
                {JSON.stringify(metrics, null, 2)}
              </pre>
            </CardContent>
          </Card>
        )}

        {data.status === 'failed' && (
          <Card>
            <CardContent className="p-6 text-center text-red-500">
              This simulation run failed. Check the mission page or audit log for details.
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
