'use client';

import { useQuery } from '@tanstack/react-query';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/lib/auth-context';
import { apiGet, handleAPIError } from '@/lib/api-config';
import { FolderGit2, Rocket, FlaskConical, Users, Radio, Compass, BarChart3, Dice5 } from 'lucide-react';
import Plot from '@/components/PlotlyChart';

interface Organization {
  id: number;
  name: string;
  slug: string;
}

interface DashboardStats {
  total_projects: number;
  total_missions: number;
  total_simulations: number;
  active_members: number;
  recent_activity: ActivityItem[];
  simulation_stats: SimulationStats;
}

interface ActivityItem {
  id: number;
  type: string;
  description: string;
  timestamp: string;
  user_name: string;
}

interface SimulationStats {
  by_type: { [key: string]: number };
  recent_runs: number[];
  timestamps: string[];
}

export default function OrganizationDashboard() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const { user, isLoading: authLoading, sessionError } = useAuth();
  const query = useQuery({
    queryKey: ['account', user?.id, 'organization', orgId, 'dashboard'],
    enabled: Boolean(user) && !authLoading,
    retry: false,
    staleTime: 0,
    queryFn: async ({ signal }) => {
      const url = `/api/v1/organizations/${encodeURIComponent(orgId)}`;
      const [organization, stats] = await Promise.all([
        apiGet<Organization>(url, { signal, cache: 'no-store' }),
        apiGet<DashboardStats>(url + '/dashboard', { signal, cache: 'no-store' }),
      ]);
      return { organization, stats };
    },
  });

  if (!authLoading && !user) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16">
        <Card className="p-6">
          <h1 className="text-xl font-bold text-ink">Organization dashboard</h1>
          {sessionError && <p className="mt-2 text-red-700" role="alert">{sessionError}</p>}
          <p className="mt-2 mb-5 text-ink-body">Sign in with an account that belongs to this organization.</p>
          <Button asChild><Link href="/login">Sign In</Link></Button>
        </Card>
      </div>
    );
  }

  if (authLoading || query.isPending) {
    return <p role="status" className="py-20 text-center text-ink-muted">Loading dashboard…</p>;
  }

  if (query.isError) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16">
        <Card className="p-6">
          <h1 className="text-lg font-medium text-ink mb-2">Dashboard unavailable</h1>
          <p className="text-ink-muted mb-4 break-words" role="alert">{handleAPIError(query.error)}</p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void query.refetch()}>Try Again</Button>
            <Button variant="outline" asChild><Link href="/orgs">Back to Organizations</Link></Button>
          </div>
        </Card>
      </div>
    );
  }

  const { organization, stats } = query.data;
  const hasRecentRuns = stats.simulation_stats.recent_runs.some(count => count > 0);

  return (
    <div className="min-h-screen bg-paper">
      {/* Page Header */}
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col xl:flex-row xl:items-center xl:justify-between gap-4">
            <div className="min-w-0">
              <div className="flex min-w-0 items-center gap-3">
                <Link href="/orgs" aria-label="Back to organizations" className="text-ink-muted hover:text-ink-body">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                  </svg>
                </Link>
                <div aria-hidden className="shrink-0 w-10 h-10 bg-ink rounded-lg flex items-center justify-center text-white font-bold">
                  {Array.from(organization.name)[0]}
                </div>
                <div className="min-w-0 break-words">
                  <h1 className="text-2xl font-bold text-ink">{organization.name}</h1>
                  <p className="text-sm text-ink-muted">{organization.slug}</p>
                </div>
              </div>
            </div>
            <div className="flex shrink-0 flex-wrap items-center gap-3">
              <Button variant="outline" onClick={() => router.push(`/orgs/${orgId}/settings`)}>
                Settings
              </Button>
              <Button variant="outline" onClick={() => router.push(`/orgs/${orgId}/members`)}>
                Members
              </Button>
              <Button variant="outline" onClick={() => router.push(`/orgs/${orgId}/audit`)}>
                Audit Log
              </Button>
              <Button variant="outline" onClick={() => router.push(`/orgs/${orgId}/projects`)}>
                View Projects
              </Button>
              <Button className="bg-accent hover:bg-accent-hover" onClick={() => router.push(`/orgs/${orgId}/projects/new`)}>
                New Project
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {stats.total_projects === 0 && (
          <Card className="p-5 border-rule">
            <h2 className="text-lg font-semibold text-ink">Start your first project</h2>
            <p className="mt-1 text-sm text-ink-body">
              Choose New Project to organize missions and track their simulation runs.
            </p>
          </Card>
        )}
        {/* KPI Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { title: 'Total Projects', value: stats.total_projects, subtitle: 'Across the organization', icon: <FolderGit2 className="h-5 w-5" /> },
            { title: 'Missions Planned', value: stats.total_missions, subtitle: 'Across all projects', icon: <Rocket className="h-5 w-5" /> },
            { title: 'Simulation Runs', value: stats.total_simulations, subtitle: 'All run statuses', icon: <FlaskConical className="h-5 w-5" /> },
            { title: 'Members', value: stats.active_members, subtitle: 'Organization memberships', icon: <Users className="h-5 w-5" /> },
          ].map((kpi, idx) => (
            <Card key={idx}>
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm font-medium text-ink-muted">{kpi.title}</CardTitle>
                  <span className="text-ink-muted">{kpi.icon}</span>
                </div>
              </CardHeader>
              <CardContent>
                <div className="text-3xl font-bold text-ink">{kpi.value}</div>
                <p className="text-xs text-ink-muted">{kpi.subtitle}</p>
              </CardContent>
            </Card>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Simulation Activity Chart */}
          <Card>
            <CardHeader>
              <CardTitle>Simulation Activity</CardTitle>
              <CardDescription>Runs created in the past seven days</CardDescription>
            </CardHeader>
            <CardContent>
              {hasRecentRuns ? (
                <Plot
                  data={[
                    {
                      x: stats.simulation_stats.timestamps,
                      y: stats.simulation_stats.recent_runs,
                      type: 'scatter',
                      mode: 'lines+markers',
                      fill: 'tozeroy',
                      name: 'Simulations',
                      line: { color: '#3b82f6', width: 2 },
                      marker: { size: 6 },
                    },
                  ]}
                  layout={{
                    autosize: true,
                    xaxis: { title: 'Date', gridcolor: '#e2e8f0' },
                    yaxis: { title: 'Simulations', gridcolor: '#e2e8f0' },
                    margin: { l: 50, r: 30, t: 20, b: 50 },
                    showlegend: false,
                    paper_bgcolor: 'transparent',
                    plot_bgcolor: 'transparent',
                  }}
                  useResizeHandler={true}
                  style={{ width: '100%', height: '300px' }}
                  config={{ displayModeBar: false }}
                />
              ) : (
                <div className="h-[300px] flex items-center justify-center text-ink-muted">
                  <p>No runs in the past seven days.</p>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Simulation Types Distribution */}
          <Card>
            <CardHeader>
              <CardTitle>Simulation Types</CardTitle>
              <CardDescription>Runs by category in the past 30 days</CardDescription>
            </CardHeader>
            <CardContent>
              {Object.keys(stats.simulation_stats.by_type).length > 0 ? (
                <Plot
                  data={[
                    {
                      values: Object.values(stats.simulation_stats.by_type),
                      labels: Object.keys(stats.simulation_stats.by_type),
                      type: 'pie',
                      hole: 0.4,
                      marker: {
                        colors: ['#3b82f6', '#10b981', '#8b5cf6', '#f59e0b', '#ef4444'],
                      },
                    },
                  ]}
                  layout={{
                    autosize: true,
                    margin: { l: 20, r: 20, t: 20, b: 20 },
                    showlegend: true,
                    legend: { orientation: 'h', y: -0.1 },
                    paper_bgcolor: 'transparent',
                    plot_bgcolor: 'transparent',
                  }}
                  useResizeHandler={true}
                  style={{ width: '100%', height: '300px' }}
                  config={{ displayModeBar: false }}
                />
              ) : (
                <div className="h-[300px] flex items-center justify-center text-ink-muted">
                  <p>No runs in the past 30 days.</p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Recent Activity */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Recent Activity</CardTitle>
                <CardDescription>Latest actions across your organization</CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {stats.recent_activity.length > 0 ? (
              <div className="space-y-4">
                {stats.recent_activity.map((activity) => (
                  <div key={activity.id} className="flex items-start gap-4 pb-4 border-b border-rule last:border-0">
                    <div className={`flex-shrink-0 w-10 h-10 rounded-full flex items-center justify-center ${
                      activity.type === 'simulation' ? 'bg-accent-soft text-accent' :
                      activity.type === 'project' ? 'bg-emerald-50 text-emerald-700' :
                      activity.type === 'mission' ? 'bg-paper-sunk text-ink' :
                      'bg-amber-50 text-amber-700'
                    }`}>
                      {activity.type === 'simulation' ? <FlaskConical className="h-4 w-4" /> :
                       activity.type === 'project' ? <FolderGit2 className="h-4 w-4" /> :
                       activity.type === 'mission' ? <Rocket className="h-4 w-4" /> : <Radio className="h-4 w-4" />}
                    </div>
                    <div className="flex-1 min-w-0 break-words">
                      <p className="text-sm font-medium text-ink">{activity.description}</p>
                      <p className="text-xs text-ink-muted">
                        by {activity.user_name} • {new Date(activity.timestamp).toLocaleDateString()}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-12 text-ink-muted">
                <p>No recent activity</p>
                <p className="text-sm">Start by creating a project or running a simulation</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Quick Actions */}
        <Card>
          <CardHeader>
            <CardTitle>Quick Actions</CardTitle>
            <CardDescription>Explore standalone simulations. To save a run here, launch it from a project mission.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {[
                { label: 'INS Simulation', desc: 'Navigation analysis', href: `/simulations/nav/ins`, icon: <Compass className="h-5 w-5" /> },
                { label: 'EKF Fusion', desc: 'Sensor fusion', href: `/simulations/nav/ekf`, icon: <BarChart3 className="h-5 w-5" /> },
                { label: 'OFDM Test', desc: 'Communications', href: `/simulations/comms/ofdm`, icon: <Radio className="h-5 w-5" /> },
                { label: 'Monte Carlo', desc: 'Statistical analysis', href: `/simulations/nav/monte-carlo`, icon: <Dice5 className="h-5 w-5" /> },
              ].map((action, idx) => (
                <Button key={idx} asChild
                  variant="outline"
                  className="w-full h-auto py-4 flex flex-col items-center gap-2 hover:bg-paper"
                >
                  <Link href={action.href}>
                    <span className="text-ink-muted">{action.icon}</span>
                    <div className="text-center">
                      <div className="font-semibold">{action.label}</div>
                      <div className="text-xs text-ink-muted">{action.desc}</div>
                    </div>
                  </Link>
                </Button>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
