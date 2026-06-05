'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Play, Activity, Clock, CheckCircle, XCircle, X, Cpu } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, apiPost, handleAPIError, getAuthTokenValue } from '@/lib/api-config';
import { SimulationStatusMonitor } from '@/components/SimulationStatusMonitor';

interface Mission {
  id: number;
  name: string;
  description: string;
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
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const projectId = params.projectId as string;
  const missionId = params.missionId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [mission, setMission] = useState<Mission | null>(null);
  const [runs, setRuns] = useState<SimulationRun[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showRunDialog, setShowRunDialog] = useState(false);
  const [selectedSimType, setSelectedSimType] = useState('full_fusion');
  const [isLaunching, setIsLaunching] = useState(false);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);

  const token = typeof window !== 'undefined' ? getAuthTokenValue() : null;

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated) {
      fetchData();
    }
  }, [orgId, projectId, missionId, isAuthenticated, authLoading]);

  const fetchData = async () => {
    try {
      const [missionData, runsData] = await Promise.all([
        apiGet<Mission>(`/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}`),
        apiGet<SimulationRun[]>(`/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}/runs`),
      ]);
      setMission(missionData);
      setRuns(runsData);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  const handleLaunchRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLaunching(true);
    try {
      const run = await apiPost<{ id: number }>(
        `/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}/runs`,
        {
          simulation_type: selectedSimType === 'monte_carlo' ? 'monte_carlo' : 'single',
          parameters: { simulation_type: selectedSimType },
        }
      );
      setShowRunDialog(false);
      setActiveRunId(run.id);
      fetchData();
    } catch (err) {
      alert(`Failed to launch run: ${handleAPIError(err)}`);
    } finally {
      setIsLaunching(false);
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed': return <CheckCircle className="h-4 w-4 text-green-500" />;
      case 'running': return <Activity className="h-4 w-4 text-blue-500 animate-pulse" />;
      case 'failed': return <XCircle className="h-4 w-4 text-red-500" />;
      default: return <Clock className="h-4 w-4 text-yellow-500" />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed': return 'bg-green-500/10 text-green-500';
      case 'running': return 'bg-blue-500/10 text-blue-500';
      case 'failed': return 'bg-red-500/10 text-red-500';
      default: return 'bg-yellow-500/10 text-yellow-500';
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto"></div>
          <p className="mt-4 text-slate-500">Loading mission...</p>
        </div>
      </div>
    );
  }

  if (error || !mission) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <h3 className="text-lg font-medium mb-2">Error Loading Mission</h3>
            <p className="text-slate-500 mb-4">{error || 'Mission not found'}</p>
            <Button onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}`)}>Back to Project</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-900">
      {/* Header */}
      <div className="bg-white dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/projects/${projectId}`} className="text-slate-500 hover:text-slate-700 dark:hover:text-slate-300">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-white">{mission.name}</h1>
                <Badge variant="outline">{mission.vehicle_model}</Badge>
              </div>
              <p className="text-slate-600 dark:text-slate-400">
                {mission.description || 'No description provided'}
              </p>
            </div>
            <Button className="bg-blue-600 hover:bg-blue-700" onClick={() => setShowRunDialog(true)}>
              <Play className="mr-2 h-4 w-4" />
              Run Simulation
            </Button>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* Active run live monitor */}
        {activeRunId && token && (
          <div>
            <h2 className="text-lg font-semibold mb-3 flex items-center gap-2">
              <Cpu className="h-5 w-5" /> Live Run Monitor
            </h2>
            <SimulationStatusMonitor
              simulationRunId={activeRunId}
              token={token}
              onComplete={() => fetchData()}
            />
          </div>
        )}

        {/* Mission config */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Sensor Configuration</CardTitle>
            </CardHeader>
            <CardContent>
              {mission.sensor_config ? (
                <pre className="text-xs bg-slate-100 dark:bg-slate-800 rounded p-3 overflow-auto">
                  {JSON.stringify(mission.sensor_config, null, 2)}
                </pre>
              ) : (
                <p className="text-sm text-muted-foreground">Using default sensor suite (IMU, DVL, LBL, pressure)</p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Environment</CardTitle>
            </CardHeader>
            <CardContent>
              {mission.environment_config ? (
                <pre className="text-xs bg-slate-100 dark:bg-slate-800 rounded p-3 overflow-auto">
                  {JSON.stringify(mission.environment_config, null, 2)}
                </pre>
              ) : (
                <p className="text-sm text-muted-foreground">Using default ocean environment</p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Runs */}
        <div>
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white mb-4">Simulation Runs</h2>
          {runs.length > 0 ? (
            <Card>
              <CardContent className="p-0">
                <div className="divide-y divide-slate-100 dark:divide-slate-700">
                  {runs.map((run) => (
                    <div key={run.id} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <div className="flex items-center gap-4">
                        {getStatusIcon(run.status)}
                        <div>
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
                      <div className="flex items-center gap-3">
                        <Badge className={getStatusColor(run.status)}>{run.status}</Badge>
                        {(run.status === 'running' || run.status === 'pending') && token && (
                          <Button variant="outline" size="sm" onClick={() => setActiveRunId(run.id)}>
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
                  Launch your first simulation to see navigation performance for this mission.
                </p>
                <Button onClick={() => setShowRunDialog(true)}>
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
          <Card className="w-full max-w-lg">
            <form onSubmit={handleLaunchRun}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Launch Simulation</CardTitle>
                  <button type="button" onClick={() => setShowRunDialog(false)} className="text-slate-400 hover:text-slate-600">
                    <X className="h-5 w-5" />
                  </button>
                </div>
                <CardDescription>Select a simulation type to run for this mission</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="sim-type">Simulation Type</Label>
                  <select
                    id="sim-type"
                    value={selectedSimType}
                    onChange={(e) => setSelectedSimType(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {SIMULATION_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>{t.label}</option>
                    ))}
                  </select>
                </div>
                <p className="text-xs text-muted-foreground">
                  The run will execute asynchronously. You can monitor live progress once launched.
                </p>
              </CardContent>
              <CardFooter className="flex gap-3">
                <Button type="submit" disabled={isLaunching} className="bg-blue-600 hover:bg-blue-700">
                  {isLaunching ? 'Launching...' : 'Launch Run'}
                </Button>
                <Button type="button" variant="outline" onClick={() => setShowRunDialog(false)}>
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
