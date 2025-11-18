'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Activity, Users, FolderGit2, Rocket, TrendingUp, Clock } from 'lucide-react';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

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

  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetchDashboardData();
  }, [orgId]);

  const fetchDashboardData = async () => {
    try {
      const token = localStorage.getItem('access_token');
      if (!token) {
        router.push('/login');
        return;
      }

      const response = await fetch(`http://localhost:8000/api/organizations/${orgId}/dashboard`, {
        headers: {
          'Authorization': `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error('Failed to fetch dashboard data');
      }

      const data = await response.json();
      setStats(data);
    } catch (error) {
      console.error('Error fetching dashboard:', error);
    } finally {
      setIsLoading(false);
    }
  };

  if (isLoading) {
    return (
      <div className="container mx-auto p-6">
        <div className="flex items-center justify-center h-96">
          <div className="text-center">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary mx-auto"></div>
            <p className="mt-4 text-muted-foreground">Loading dashboard...</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-3xl font-bold">Organization Dashboard</h1>
          <p className="text-muted-foreground">Overview of projects, missions, and simulations</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => router.push(`/orgs/${orgId}/projects`)}>
            View Projects
          </Button>
          <Button onClick={() => router.push(`/orgs/${orgId}/projects/new`)} variant="default">
            New Project
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Projects</CardTitle>
            <FolderGit2 className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats?.total_projects || 0}</div>
            <p className="text-xs text-muted-foreground">Active and archived</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Missions Planned</CardTitle>
            <Rocket className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats?.total_missions || 0}</div>
            <p className="text-xs text-muted-foreground">Across all projects</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Simulations Run</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats?.total_simulations || 0}</div>
            <p className="text-xs text-muted-foreground">Navigation & Communications</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Active Members</CardTitle>
            <Users className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats?.active_members || 0}</div>
            <p className="text-xs text-muted-foreground">Contributors this month</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Simulation Activity Chart */}
        <Card>
          <CardHeader>
            <CardTitle>Simulation Activity</CardTitle>
            <CardDescription>Number of simulations run over time</CardDescription>
          </CardHeader>
          <CardContent>
            {stats?.simulation_stats && (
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
                  xaxis: { title: 'Date' },
                  yaxis: { title: 'Number of Simulations' },
                  margin: { l: 50, r: 30, t: 30, b: 50 },
                  showlegend: false,
                }}
                useResizeHandler={true}
                style={{ width: '100%', height: '300px' }}
              />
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
            {stats?.simulation_stats?.by_type && (
              <Plot
                data={[
                  {
                    values: Object.values(stats.simulation_stats.by_type),
                    labels: Object.keys(stats.simulation_stats.by_type),
                    type: 'pie',
                    marker: {
                      colors: ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6'],
                    },
                  },
                ]}
                layout={{
                  autosize: true,
                  margin: { l: 30, r: 30, t: 30, b: 30 },
                  showlegend: true,
                }}
                useResizeHandler={true}
                style={{ width: '100%', height: '300px' }}
              />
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
            <Clock className="h-5 w-5 text-muted-foreground" />
          </div>
        </CardHeader>
        <CardContent>
          {stats?.recent_activity && stats.recent_activity.length > 0 ? (
            <div className="space-y-4">
              {stats.recent_activity.map((activity) => (
                <div key={activity.id} className="flex items-start gap-4 pb-4 border-b last:border-0">
                  <div className="flex-shrink-0 w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                    <Activity className="h-5 w-5 text-primary" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium">{activity.description}</p>
                    <p className="text-xs text-muted-foreground">
                      by {activity.user_name} • {new Date(activity.timestamp).toLocaleDateString()}
                    </p>
                  </div>
                  <div className="flex-shrink-0">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-primary/10 text-primary">
                      {activity.type}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-12 text-muted-foreground">
              <Activity className="h-12 w-12 mx-auto mb-4 opacity-20" />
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
          <CardDescription>Common tasks and shortcuts</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Button
              variant="outline"
              className="h-auto py-4 flex flex-col items-center gap-2"
              onClick={() => router.push('/demos/nav/ins')}
            >
              <Activity className="h-6 w-6" />
              <div className="text-center">
                <div className="font-semibold">Run INS Simulation</div>
                <div className="text-xs text-muted-foreground">Navigation demo</div>
              </div>
            </Button>

            <Button
              variant="outline"
              className="h-auto py-4 flex flex-col items-center gap-2"
              onClick={() => router.push('/demos/comms/modulation')}
            >
              <TrendingUp className="h-6 w-6" />
              <div className="text-center">
                <div className="font-semibold">Test Modulation</div>
                <div className="text-xs text-muted-foreground">Communications demo</div>
              </div>
            </Button>

            <Button
              variant="outline"
              className="h-auto py-4 flex flex-col items-center gap-2"
              onClick={() => router.push(`/orgs/${orgId}/projects/new`)}
            >
              <FolderGit2 className="h-6 w-6" />
              <div className="text-center">
                <div className="font-semibold">New Project</div>
                <div className="text-xs text-muted-foreground">Start planning</div>
              </div>
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
