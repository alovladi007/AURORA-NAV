'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Play, Activity, Clock, CheckCircle, XCircle, X, Cpu, Upload, GitCompare } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { API_ENDPOINTS, apiGet, apiPost, handleAPIError, getAuthTokenValue } from '@/lib/api-config';
import { SimulationStatusMonitor } from '@/components/SimulationStatusMonitor';

interface Mission {
  id: number;
  name: string;
  description: string | null;
  vehicle_model: string;
  environment_config: Record<string, any> | null;
  sensor_config: Record<string, any> | null;
  waypoints: any[] | null;
  mission_duration_estimate_s: number | null;
  created_at: string;
}

interface SimulationRun {
  id: number;
  simulation_type: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  parameters: Record<string, any> | null;
  summary_metrics: Record<string, any> | null;
  error_message: string | null;
  created_at: string;
}

const SIMULATION_TYPES = [
  { value: 'ins_drift', label: 'INS Drift Analysis' },
  { value: 'dvl_aiding', label: 'DVL Aiding' },
  { value: 'lbl_positioning', label: 'LBL Positioning' },
  { value: 'full_fusion', label: 'Full EKF Fusion (INS+DVL+LBL+Pressure)' },
];

export default function MissionDetailPage() {
  const { orgId, projectId, missionId } = useParams<{ orgId: string; projectId: string; missionId: string }>();
  const { user, isLoading: authLoading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!authLoading && !user) router.push('/login');
  }, [authLoading, user, router]);

  if (authLoading || !user) return <p className="py-20 text-center text-ink-muted" role="status">Checking your account…</p>;
  return (
    <MissionWorkspace key={`${user.id}-${orgId}-${projectId}-${missionId}`}
      orgId={orgId} projectId={projectId} missionId={missionId} />
  );
}

function MissionWorkspace({ orgId, projectId, missionId }: { orgId: string; projectId: string; missionId: string }) {
  const router = useRouter();
  const missionUrl = API_ENDPOINTS.MISSIONS.GET(orgId, projectId, missionId);

  const [mission, setMission] = useState<Mission | null>(null);
  const [runs, setRuns] = useState<SimulationRun[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showRunDialog, setShowRunDialog] = useState(false);
  const [selectedSimType, setSelectedSimType] = useState('full_fusion');
  const [isLaunching, setIsLaunching] = useState(false);
  const [launchError, setLaunchError] = useState('');
  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const [selectedRuns, setSelectedRuns] = useState<number[]>([]);
  const fileInputRef = React.useRef<HTMLInputElement>(null);
  const monitorRef = React.useRef<HTMLElement>(null);

  const token = typeof window !== 'undefined' ? getAuthTokenValue() : null;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function fetchData() {
      try {
        const [missionData, runsData] = await Promise.all([
          apiGet<Mission>(missionUrl, { signal, cache: 'no-store' }),
          apiGet<SimulationRun[]>(missionUrl + '/runs', { signal, cache: 'no-store' }),
        ]);
        if (signal.aborted) return;
        setMission(missionData);
        setRuns(runsData);
      } catch (err) {
        if (!signal.aborted) setError(handleAPIError(err));
      } finally {
        if (!signal.aborted) setIsLoading(false);
      }
    }
    void fetchData();
    return () => controller.abort();
  }, [missionUrl]);

  useEffect(() => {
    if (activeRunId) monitorRef.current?.focus();
  }, [activeRunId]);

  const handleLaunchRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isLaunching) return;
    setIsLaunching(true);
    setLaunchError('');
    try {
      const run = await apiPost<SimulationRun>(
        missionUrl + '/runs',
        {
          simulation_type: selectedSimType === 'monte_carlo' ? 'monte_carlo' : 'single',
          parameters: { simulation_type: selectedSimType },
        }
      );
      setShowRunDialog(false);
      // The POST returns the stored row. Avoid racing a second list request
      // against a fast terminal response from the status endpoint.
      setRuns(previous => [run, ...previous.filter(item => item.id !== run.id)]);
      setActiveRunId(run.id);
    } catch (err) {
      setLaunchError(handleAPIError(err));
    } finally {
      setIsLaunching(false);
    }
  };

  const handleImportWaypoints = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsImporting(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await fetch(
        missionUrl + '/waypoints/import?mode=replace',
        {
          method: 'POST',
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: formData,
        }
      );
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Import failed (${res.status})`);
      }
      setMission(await res.json());
      alert(`Imported waypoints from ${file.name}`);
    } catch (err) {
      alert(`Waypoint import failed: ${err instanceof Error ? err.message : 'Unknown error'}`);
    } finally {
      setIsImporting(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const toggleRunSelection = (runId: number) => {
    setSelectedRuns((prev) =>
      prev.includes(runId) ? prev.filter((id) => id !== runId) : [...prev, runId]
    );
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed': return <CheckCircle className="h-4 w-4 text-emerald-700" />;
      case 'running': return <Activity className="h-4 w-4 text-accent animate-pulse" />;
      case 'failed': return <XCircle className="h-4 w-4 text-red-700" />;
      case 'cancelled': return <XCircle className="h-4 w-4 text-ink-muted" />;
      default: return <Clock className="h-4 w-4 text-amber-700" />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed': return 'bg-emerald-50 text-emerald-700 border border-emerald-200';
      case 'running': return 'bg-accent-soft text-accent border border-rule';
      case 'failed': return 'bg-red-50 text-red-700 border border-red-200';
      case 'cancelled': return 'bg-paper-alt text-ink-body border border-rule';
      default: return 'bg-amber-50 text-amber-700 border border-amber-200';
    }
  };

  if (isLoading) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent mx-auto"></div>
          <p className="mt-4 text-ink-muted">Loading mission...</p>
        </div>
      </div>
    );
  }

  if (error || !mission) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <h3 className="text-lg font-medium mb-2">Error Loading Mission</h3>
            <p className="text-ink-muted mb-4">{error || 'Mission not found'}</p>
            <Button onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}`)}>Back to Project</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      {/* Header */}
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="min-w-0 break-words">
              <div className="flex flex-wrap items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/projects/${projectId}`} aria-label="Back to project" className="text-ink-muted hover:text-ink-body">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="min-w-0 text-2xl font-bold text-ink">{mission.name}</h1>
                <Badge variant="outline" className="min-w-0 break-all">{mission.vehicle_model}</Badge>
              </div>
              <p className="text-ink-body">
                {mission.description || 'No description provided'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <input
                ref={fileInputRef}
                type="file"
                accept=".json,.csv"
                className="hidden"
                onChange={handleImportWaypoints}
              />
              <Button variant="outline" disabled={isImporting} onClick={() => fileInputRef.current?.click()}>
                <Upload className="mr-2 h-4 w-4" />
                {isImporting ? 'Importing...' : 'Import Waypoints'}
              </Button>
              <Button className="bg-accent hover:bg-accent-hover" onClick={() => { setLaunchError(''); setShowRunDialog(true); }}>
                <Play className="mr-2 h-4 w-4" />
                Run Simulation
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {activeRunId !== null && (
          <section ref={monitorRef} tabIndex={-1} aria-labelledby="monitor-title" className="scroll-mt-20">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <h2 id="monitor-title" className="text-lg font-semibold flex items-center gap-2">
                <Cpu className="h-5 w-5" /> Run Monitor
              </h2>
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" size="sm" asChild>
                  <Link href={`/orgs/${orgId}/projects/${projectId}/missions/${missionId}/runs/${activeRunId}`}>Run details</Link>
                </Button>
                <Button variant="outline" size="sm" onClick={() => setActiveRunId(null)}>Close monitor</Button>
              </div>
            </div>
            <SimulationStatusMonitor
              orgId={orgId}
              projectId={projectId}
              missionId={missionId}
              simulationRunId={activeRunId}
              onStatus={update => setRuns(previous => previous.map(run => run.id !== update.run_id ? run : {
                ...run,
                status: update.status,
                started_at: update.started_at,
                completed_at: update.completed_at,
                error_message: update.error_message ?? null,
                summary_metrics: update.summary_metrics ?? run.summary_metrics,
              }))}
            />
          </section>
        )}

        {/* Mission config */}
        <div>
          <h2 className="text-lg font-semibold text-ink">Saved mission settings</h2>
          <p className="mt-1 max-w-3xl text-sm text-ink-body">
            Runs launched here use a synthetic scenario. The mission groups your results.
            Its saved waypoints, vehicle model, sensors, environment and duration do not change the simulation.
          </p>
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Sensor Configuration</CardTitle>
            </CardHeader>
            <CardContent>
              {mission.sensor_config ? (
                <pre className="text-xs bg-paper-alt rounded p-3 overflow-auto">
                  {JSON.stringify(mission.sensor_config, null, 2)}
                </pre>
              ) : (
                <p className="text-sm text-muted-foreground">No sensor settings saved.</p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Environment</CardTitle>
            </CardHeader>
            <CardContent>
              {mission.environment_config ? (
                <pre className="text-xs bg-paper-alt rounded p-3 overflow-auto">
                  {JSON.stringify(mission.environment_config, null, 2)}
                </pre>
              ) : (
                <p className="text-sm text-muted-foreground">No environment settings saved.</p>
              )}
            </CardContent>
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-base">
                Waypoints{mission.waypoints ? ` (${mission.waypoints.length})` : ''}
              </CardTitle>
              <CardDescription>Import from JSON or CSV using the button above</CardDescription>
            </CardHeader>
            <CardContent>
              {mission.waypoints && mission.waypoints.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left text-muted-foreground border-b border-rule">
                        <th className="p-2">#</th>
                        <th className="p-2">Latitude</th>
                        <th className="p-2">Longitude</th>
                        <th className="p-2">Depth (m)</th>
                        <th className="p-2">Time (s)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-rule">
                      {mission.waypoints.slice(0, 10).map((wp: any, i: number) => (
                        <tr key={i}>
                          <td className="p-2 text-muted-foreground">{i + 1}</td>
                          <td className="p-2">{wp.lat ?? '—'}</td>
                          <td className="p-2">{wp.lon ?? '—'}</td>
                          <td className="p-2">{wp.depth ?? '—'}</td>
                          <td className="p-2">{wp.time ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {mission.waypoints.length > 10 && (
                    <p className="text-xs text-muted-foreground mt-2">
                      … and {mission.waypoints.length - 10} more
                    </p>
                  )}
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">No waypoints defined yet.</p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Runs */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <h2 className="text-lg font-semibold text-ink">Simulation Runs</h2>
            {selectedRuns.length >= 2 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/missions/${missionId}/compare?runs=${selectedRuns.join(',')}`)}
              >
                <GitCompare className="mr-2 h-4 w-4" />
                Compare {selectedRuns.length} Runs
              </Button>
            )}
          </div>
          {runs.length > 0 ? (
            <Card>
              <CardContent className="p-0">
                <div className="divide-y divide-rule">
                  {runs.map((run) => (
                    <div key={run.id} className="flex flex-wrap items-center justify-between gap-3 p-4 hover:bg-paper">
                      <div className="flex min-w-0 items-center gap-4">
                        <input
                          type="checkbox"
                          checked={selectedRuns.includes(run.id)}
                          onChange={() => toggleRunSelection(run.id)}
                          disabled={run.status !== 'completed'}
                          className="h-4 w-4 rounded border-rule"
                          title={run.status === 'completed' ? 'Select for comparison' : 'Only completed runs can be compared'}
                        />
                        {getStatusIcon(run.status)}
                        <div className="min-w-0 break-words">
                          <div className="font-medium text-sm">
                            Run #{run.id} · {run.parameters?.simulation_type || run.simulation_type}
                          </div>
                          <div className="text-xs text-muted-foreground">
                            {new Date(run.created_at).toLocaleString()}
                            {run.summary_metrics?.final_error_m != null && (
                              <span className="ml-2">· final error: {Number(run.summary_metrics.final_error_m).toFixed(2)}m</span>
                            )}
                          </div>
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-3">
                        <Badge className={getStatusColor(run.status)}>{run.status}</Badge>
                        {(run.status === 'running' || run.status === 'pending') && token && (
                          <Button variant="outline" size="sm"
                            onClick={() => activeRunId === run.id ? monitorRef.current?.focus() : setActiveRunId(run.id)}>
                            Monitor
                          </Button>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/missions/${missionId}/runs/${run.id}`)}
                        >
                          View Results
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-16">
                <Play className="h-16 w-16 text-muted-foreground/20 mb-4" />
                <h3 className="text-lg font-semibold mb-2">No simulation runs yet</h3>
                <p className="text-muted-foreground text-center mb-6 max-w-sm">
                  Launch a synthetic simulation and save the results here.
                </p>
                <Button onClick={() => { setLaunchError(''); setShowRunDialog(true); }}>
                  <Play className="mr-2 h-4 w-4" />
                  Run First Simulation
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Run Dialog */}
      {showRunDialog && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <Card className="w-full max-w-lg max-h-full overflow-y-auto" role="dialog" aria-modal="true" aria-labelledby="launch-title">
            <form onSubmit={handleLaunchRun}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle id="launch-title">Launch Simulation</CardTitle>
                  <button type="button" aria-label="Close launch dialog" disabled={isLaunching} onClick={() => setShowRunDialog(false)} className="text-ink-muted hover:text-ink-body">
                    <X className="h-5 w-5" />
                  </button>
                </div>
                <CardDescription>The run will be saved under this mission.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="sim-type">Simulation Type</Label>
                  <select
                    id="sim-type"
                    aria-describedby="launch-inputs"
                    disabled={isLaunching}
                    autoFocus
                    value={selectedSimType}
                    onChange={(e) => setSelectedSimType(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {SIMULATION_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>{t.label}</option>
                    ))}
                  </select>
                </div>
                <p id="launch-inputs" className="text-sm text-ink-body">
                  Only the selected simulation type goes to the worker. It uses the scenario’s default inputs.
                  Saved waypoints, vehicle model, sensors, environment and duration are excluded.
                </p>
                <p className="text-xs text-muted-foreground">
                  The monitor checks run status every three seconds. Some workers only report when a run starts and ends.
                </p>
                {launchError && <p role="alert" className="break-words text-sm text-red-700">{launchError}</p>}
              </CardContent>
              <CardFooter className="flex gap-3">
                <Button type="submit" disabled={isLaunching} className="bg-accent hover:bg-accent-hover">
                  {isLaunching ? 'Launching...' : 'Launch Run'}
                </Button>
                <Button type="button" variant="outline" disabled={isLaunching} onClick={() => setShowRunDialog(false)}>
                  Cancel
                </Button>
              </CardFooter>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
