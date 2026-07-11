'use client';

import React, { Suspense, useEffect, useState } from 'react';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, GitCompare } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, handleAPIError } from '@/lib/api-config';
import Plot from '@/components/PlotlyChart';

interface RunResults {
  run_id: number;
  status: string;
  simulation_type: string;
  summary_metrics: Record<string, any>;
  parameters: Record<string, any>;
  results?: any;
}

const RUN_COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444', '#06b6d4'];

function CompareContent() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const orgId = params.orgId as string;
  const projectId = params.projectId as string;
  const missionId = params.missionId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const runIds = (searchParams.get('runs') || '')
    .split(',')
    .map((s) => parseInt(s.trim(), 10))
    .filter((n) => !Number.isNaN(n));

  const [runs, setRuns] = useState<RunResults[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const basePath = `/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}/runs`;

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated && runIds.length >= 2) {
      fetchAll();
    } else if (isAuthenticated) {
      setError('Select at least two runs to compare (e.g. ?runs=1,2)');
      setIsLoading(false);
    }
  }, [isAuthenticated, authLoading]);

  const fetchAll = async () => {
    try {
      const results = await Promise.all(
        runIds.map((id) => apiGet<RunResults>(`${basePath}/${id}/results`))
      );
      setRuns(results);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  if (error || runs.length < 2) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <h3 className="text-lg font-medium mb-2">Cannot Compare</h3>
            <p className="text-slate-500 mb-4">{error || 'Not enough runs loaded'}</p>
            <Button onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/missions/${missionId}`)}>
              Back to Mission
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  // Union of all numeric metric keys across the compared runs
  const metricKeys = Array.from(
    new Set(
      runs.flatMap((r) =>
        Object.entries(r.summary_metrics || {})
          .filter(([, v]) => typeof v === 'number')
          .map(([k]) => k)
      )
    )
  );

  // Overlaid error traces (one per run that has per-step errors)
  const errorTraces = runs.flatMap((run, idx) => {
    const traces: any[] = [];
    const errs = run.results?.errors;
    if (errs?.ekf_horizontal_error_m) {
      traces.push({
        y: errs.ekf_horizontal_error_m,
        type: 'scatter',
        mode: 'lines',
        name: `Run #${run.run_id} EKF`,
        line: { color: RUN_COLORS[idx % RUN_COLORS.length], width: 2 },
      });
    } else if (errs?.ins_horizontal_error_m) {
      traces.push({
        y: errs.ins_horizontal_error_m,
        type: 'scatter',
        mode: 'lines',
        name: `Run #${run.run_id} INS`,
        line: { color: RUN_COLORS[idx % RUN_COLORS.length], width: 2, dash: 'dot' },
      });
    }
    return traces;
  });

  // Bar chart of a headline metric across runs
  const headlineKey =
    ['ekf_final_error_m', 'final_error_m', 'cep_m', 'rms_error_m'].find((k) =>
      metricKeys.includes(k)
    ) || metricKeys[0];

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-900">
      <div className="bg-white dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex items-center gap-3">
            <Link
              href={`/orgs/${orgId}/projects/${projectId}/missions/${missionId}`}
              className="text-slate-500 hover:text-slate-700 dark:hover:text-slate-300"
            >
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <GitCompare className="w-6 h-6 text-slate-400" />
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              Compare Runs {runs.map((r) => `#${r.run_id}`).join(' vs ')}
            </h1>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* Metrics table */}
        <Card>
          <CardHeader>
            <CardTitle>Summary Metrics</CardTitle>
            <CardDescription>Side-by-side comparison of all numeric metrics</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left border-b border-slate-200 dark:border-slate-700">
                    <th className="p-3 font-medium text-muted-foreground">Metric</th>
                    {runs.map((run, idx) => (
                      <th key={run.run_id} className="p-3 font-medium">
                        <span
                          className="inline-block w-3 h-3 rounded-full mr-2"
                          style={{ backgroundColor: RUN_COLORS[idx % RUN_COLORS.length] }}
                        />
                        Run #{run.run_id}
                        <div className="text-xs font-normal text-muted-foreground">
                          {run.parameters?.simulation_type || run.simulation_type}
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
                  {metricKeys.map((key) => {
                    const values = runs.map((r) => r.summary_metrics?.[key]);
                    const numeric = values.filter((v) => typeof v === 'number') as number[];
                    const best = key.includes('error') || key.includes('drift') || key.includes('cep')
                      ? Math.min(...numeric)
                      : Math.max(...numeric);
                    return (
                      <tr key={key}>
                        <td className="p-3 text-muted-foreground">{key.replace(/_/g, ' ')}</td>
                        {values.map((v, idx) => (
                          <td key={idx} className="p-3">
                            {typeof v === 'number' ? (
                              <span className={v === best && numeric.length > 1 ? 'font-bold text-green-600' : ''}>
                                {v.toFixed(3)}
                              </span>
                            ) : (
                              <span className="text-muted-foreground">—</span>
                            )}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-muted-foreground mt-3">
              Bold green = best value (lowest for error/drift metrics, highest otherwise).
            </p>
          </CardContent>
        </Card>

        {/* Headline metric bar chart */}
        {headlineKey && (
          <Card>
            <CardHeader>
              <CardTitle>{headlineKey.replace(/_/g, ' ')}</CardTitle>
            </CardHeader>
            <CardContent>
              <Plot
                data={[
                  {
                    x: runs.map((r) => `Run #${r.run_id}`),
                    y: runs.map((r) => r.summary_metrics?.[headlineKey] ?? 0),
                    type: 'bar',
                    marker: { color: runs.map((_, idx) => RUN_COLORS[idx % RUN_COLORS.length]) },
                  },
                ]}
                layout={{
                  autosize: true,
                  yaxis: { title: headlineKey.replace(/_/g, ' ') },
                  margin: { l: 60, r: 30, t: 20, b: 50 },
                  paper_bgcolor: 'transparent',
                  plot_bgcolor: 'transparent',
                }}
                useResizeHandler
                style={{ width: '100%', height: '300px' }}
                config={{ displayModeBar: false }}
              />
            </CardContent>
          </Card>
        )}

        {/* Overlaid error curves */}
        {errorTraces.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Horizontal Error Over Time</CardTitle>
              <CardDescription>Overlaid per-step position error for each run</CardDescription>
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
                style={{ width: '100%', height: '400px' }}
                config={{ displayModeBar: false }}
              />
            </CardContent>
          </Card>
        )}

        {/* Run status footer */}
        <div className="flex gap-3">
          {runs.map((run, idx) => (
            <Badge key={run.run_id} className="bg-slate-500/10 text-slate-600">
              Run #{run.run_id}: {run.status}
            </Badge>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function CompareRunsPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
        </div>
      }
    >
      <CompareContent />
    </Suspense>
  );
}
