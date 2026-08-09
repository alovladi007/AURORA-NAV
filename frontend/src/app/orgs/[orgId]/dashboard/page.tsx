'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/lib/auth-context';
import { apiGet } from '@/lib/api-config';
import { FolderGit2, Rocket, FlaskConical, Users, Radio, Compass, BarChart3, Dice5 } from 'lucide-react';
import Plot from '@/components/PlotlyChart';

interface Organization {
  id: number;
  name: string;
  description: string;
  billing_tier: string;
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

// Demo organizations for unauthenticated access
const DEMO_ORGS: { [key: string]: Organization } = {
  '1': { id: 1, name: 'AURORA Research Lab', description: 'Primary AUV navigation research and development', billing_tier: 'Enterprise' },
  '2': { id: 2, name: 'Deep Sea Exploration', description: 'Underwater vehicle communications testing', billing_tier: 'Professional' },
  '3': { id: 3, name: 'Academic Partners', description: 'University collaboration projects', billing_tier: 'Free' },
};

// Demo stats for unauthenticated access
const DEMO_STATS: DashboardStats = {
  total_projects: 12,
  total_missions: 45,
  total_simulations: 156,
  active_members: 8,
  recent_activity: [
    { id: 1, type: 'simulation', description: 'EKF Navigation simulation completed', timestamp: new Date().toISOString(), user_name: 'Demo User' },
    { id: 2, type: 'project', description: 'New project "Deep Water Test" created', timestamp: new Date(Date.now() - 86400000).toISOString(), user_name: 'Demo User' },
    { id: 3, type: 'mission', description: 'Mission planning for North Atlantic survey', timestamp: new Date(Date.now() - 172800000).toISOString(), user_name: 'Demo User' },
  ],
  simulation_stats: {
    by_type: { 'Navigation': 65, 'Communications': 48, 'ML': 28, 'Monte Carlo': 15 },
    recent_runs: [12, 18, 15, 22, 19, 25, 21],
    timestamps: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
  },
};

export default function OrganizationDashboard() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [organization, setOrganization] = useState<Organization | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // For unauthenticated users, use demo data
    if (!authLoading && !isAuthenticated) {
      const demoOrg = DEMO_ORGS[orgId] || DEMO_ORGS['1'];
      setOrganization(demoOrg);
      setStats(DEMO_STATS);
      setIsLoading(false);
      return;
    }
    if (isAuthenticated) {
      fetchData();
    }
  }, [orgId, isAuthenticated, authLoading]);

  const fetchData = async () => {
    try {
      const orgData = await apiGet<Organization>(`/api/v1/organizations/${orgId}`);
      setOrganization(orgData);

      // Try to fetch dashboard stats, but don't fail if endpoint doesn't exist yet
      try {
        const dashboardData = await apiGet<DashboardStats>(`/api/v1/organizations/${orgId}/dashboard`);
        setStats(dashboardData);
      } catch (dashErr) {
        // Endpoint not implemented yet, use empty stats
        console.warn('Dashboard endpoint not available:', dashErr);
        setStats({
          total_projects: 0,
          total_missions: 0,
          total_simulations: 0,
          active_members: 0,
          recent_activity: [],
          simulation_stats: { by_type: {}, recent_runs: [], timestamps: [] },
        });
      }
    } catch (err) {
      console.error('Error fetching dashboard:', err);
      setError(err instanceof Error ? err.message : 'Failed to load dashboard');
    } finally {
      setIsLoading(false);
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent mx-auto"></div>
          <p className="mt-4 text-ink-muted">Loading dashboard...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <div className="w-16 h-16 bg-red-50 rounded-full flex items-center justify-center mx-auto mb-4">
              <svg className="w-8 h-8 text-red-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
            <h3 className="text-lg font-medium text-ink mb-2">Error Loading Dashboard</h3>
            <p className="text-ink-muted mb-4">{error}</p>
            <Button onClick={() => router.push('/orgs')}>Back to Organizations</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!organization) {
    return null;
  }

  return (
    <div className="min-h-screen bg-paper">
      {/* Page Header */}
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3">
                <Link href="/orgs" className="text-ink-muted hover:text-ink-body">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                  </svg>
                </Link>
                <div className="w-10 h-10 bg-ink rounded-lg flex items-center justify-center text-white font-bold">
                  {organization.name.charAt(0)}
                </div>
                <div>
                  <h1 className="text-2xl font-bold text-ink">{organization.name}</h1>
                  <p className="text-sm text-ink-muted">{organization.description}</p>
                </div>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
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
        {/* KPI Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { title: 'Total Projects', value: stats?.total_projects || 0, subtitle: 'Active and archived', icon: <FolderGit2 className="h-5 w-5" /> },
            { title: 'Missions Planned', value: stats?.total_missions || 0, subtitle: 'Across all projects', icon: <Rocket className="h-5 w-5" /> },
            { title: 'Simulations Run', value: stats?.total_simulations || 0, subtitle: 'Navigation & Communications', icon: <FlaskConical className="h-5 w-5" /> },
            { title: 'Active Members', value: stats?.active_members || 0, subtitle: 'Contributors this month', icon: <Users className="h-5 w-5" /> },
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
              <CardDescription>Number of simulations run over time</CardDescription>
            </CardHeader>
            <CardContent>
              {(stats?.simulation_stats?.timestamps?.length ?? 0) > 0 ? (
                <Plot
                  data={[
                    {
                      x: stats?.simulation_stats?.timestamps ?? [],
                      y: stats?.simulation_stats?.recent_runs ?? [],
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
                  <p>No simulation data yet. Run your first simulation to see activity here.</p>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Simulation Types Distribution */}
          <Card>
            <CardHeader>
              <CardTitle>Simulation Types</CardTitle>
              <CardDescription>Distribution by simulation category</CardDescription>
            </CardHeader>
            <CardContent>
              {stats?.simulation_stats?.by_type && Object.keys(stats?.simulation_stats?.by_type ?? {}).length > 0 ? (
                <Plot
                  data={[
                    {
                      values: Object.values(stats?.simulation_stats?.by_type ?? {}),
                      labels: Object.keys(stats?.simulation_stats?.by_type ?? {}),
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
                  <p>No simulation data yet.</p>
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
            {stats?.recent_activity && stats.recent_activity.length > 0 ? (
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
                    <div className="flex-1 min-w-0">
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
            <CardDescription>Jump to common tasks and simulations</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              {[
                { label: 'INS Simulation', desc: 'Navigation analysis', href: `/simulations/nav/ins`, icon: <Compass className="h-5 w-5" /> },
                { label: 'EKF Fusion', desc: 'Sensor fusion', href: `/simulations/nav/ekf`, icon: <BarChart3 className="h-5 w-5" /> },
                { label: 'OFDM Test', desc: 'Communications', href: `/simulations/comms/ofdm`, icon: <Radio className="h-5 w-5" /> },
                { label: 'Monte Carlo', desc: 'Statistical analysis', href: `/simulations/nav/monte-carlo`, icon: <Dice5 className="h-5 w-5" /> },
              ].map((action, idx) => (
                <Link key={idx} href={action.href}>
                  <Button
                    variant="outline"
                    className="w-full h-auto py-4 flex flex-col items-center gap-2 hover:bg-paper"
                  >
                    <span className="text-ink-muted">{action.icon}</span>
                    <div className="text-center">
                      <div className="font-semibold">{action.label}</div>
                      <div className="text-xs text-ink-muted">{action.desc}</div>
                    </div>
                  </Button>
                </Link>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
