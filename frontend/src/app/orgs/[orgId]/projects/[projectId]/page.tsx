'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Plus, Rocket, Calendar, Activity, Trash2, Edit, X } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, apiPost, apiDelete, handleAPIError } from '@/lib/api-config';

interface Project {
  id: number;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
  mission_count: number;
  simulation_count: number;
}

interface Mission {
  id: number;
  name: string;
  description: string;
  vehicle_model: string;
  mission_duration_estimate_s: number | null;
  created_at: string;
  simulation_run_count: number;
  latest_run_status: string | null;
}

export default function ProjectDetailPage() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const projectId = params.projectId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [project, setProject] = useState<Project | null>(null);
  const [missions, setMissions] = useState<Mission[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create mission dialog state
  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [newMissionName, setNewMissionName] = useState('');
  const [newMissionDesc, setNewMissionDesc] = useState('');
  const [newVehicleModel, setNewVehicleModel] = useState('generic-auv');
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated) {
      fetchData();
    }
  }, [orgId, projectId, isAuthenticated, authLoading]);

  const fetchData = async () => {
    try {
      const [projectData, missionsData] = await Promise.all([
        apiGet<Project>(`/api/v1/organizations/${orgId}/projects/${projectId}`),
        apiGet<Mission[]>(`/api/v1/organizations/${orgId}/projects/${projectId}/missions`),
      ]);
      setProject(projectData);
      setMissions(missionsData);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  const handleCreateMission = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMissionName.trim()) {
      setCreateError('Mission name is required');
      return;
    }

    setIsCreating(true);
    setCreateError(null);

    try {
      await apiPost(
        `/api/v1/organizations/${orgId}/projects/${projectId}/missions`,
        {
          name: newMissionName.trim(),
          description: newMissionDesc.trim() || null,
          vehicle_model: newVehicleModel,
        }
      );
      setShowCreateDialog(false);
      setNewMissionName('');
      setNewMissionDesc('');
      setNewVehicleModel('generic-auv');
      fetchData();
    } catch (err) {
      setCreateError(handleAPIError(err));
    } finally {
      setIsCreating(false);
    }
  };

  const handleDeleteMission = async (missionId: number) => {
    if (!confirm('Delete this mission and all its simulation runs? This cannot be undone.')) {
      return;
    }
    try {
      await apiDelete(`/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}`);
      fetchData();
    } catch (err) {
      alert(`Failed to delete mission: ${handleAPIError(err)}`);
    }
  };

  const getStatusColor = (status: string | null) => {
    switch (status) {
      case 'completed': return 'bg-green-500/10 text-green-500';
      case 'running': return 'bg-blue-500/10 text-blue-500';
      case 'failed': return 'bg-red-500/10 text-red-500';
      case 'pending': return 'bg-yellow-500/10 text-yellow-500';
      default: return 'bg-gray-500/10 text-gray-500';
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto"></div>
          <p className="mt-4 text-slate-500">Loading project...</p>
        </div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <h3 className="text-lg font-medium text-slate-900 dark:text-white mb-2">Error Loading Project</h3>
            <p className="text-slate-500 mb-4">{error || 'Project not found'}</p>
            <Button onClick={() => router.push(`/orgs/${orgId}/projects`)}>Back to Projects</Button>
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
                <Link href={`/orgs/${orgId}/projects`} className="text-slate-500 hover:text-slate-700 dark:hover:text-slate-300">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-white">{project.name}</h1>
              </div>
              <p className="text-slate-600 dark:text-slate-400">
                {project.description || 'No description provided'}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <Button variant="outline" onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/edit`)}>
                <Edit className="mr-2 h-4 w-4" />
                Edit
              </Button>
              <Button className="bg-blue-600 hover:bg-blue-700" onClick={() => setShowCreateDialog(true)}>
                <Plus className="mr-2 h-4 w-4" />
                New Mission
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card>
            <CardContent className="p-4">
              <div className="text-sm text-muted-foreground">Missions</div>
              <div className="text-2xl font-bold">{missions.length}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <div className="text-sm text-muted-foreground">Total Runs</div>
              <div className="text-2xl font-bold">
                {missions.reduce((sum, m) => sum + (m.simulation_run_count || 0), 0)}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <div className="text-sm text-muted-foreground">Created</div>
              <div className="text-lg font-semibold">{new Date(project.created_at).toLocaleDateString()}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <div className="text-sm text-muted-foreground">Updated</div>
              <div className="text-lg font-semibold">{new Date(project.updated_at).toLocaleDateString()}</div>
            </CardContent>
          </Card>
        </div>

        {/* Missions */}
        <div>
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white mb-4">Missions</h2>
          {missions.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {missions.map((mission) => (
                <Card key={mission.id} className="flex flex-col hover:shadow-lg transition-shadow">
                  <CardHeader>
                    <div className="flex items-start justify-between">
                      <Rocket className="h-8 w-8 text-primary" />
                      {mission.latest_run_status && (
                        <Badge className={getStatusColor(mission.latest_run_status)}>
                          {mission.latest_run_status}
                        </Badge>
                      )}
                    </div>
                    <CardTitle className="mt-4">{mission.name}</CardTitle>
                    <CardDescription className="line-clamp-2">
                      {mission.description || 'No description'}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="flex-1">
                    <div className="space-y-2 text-sm">
                      <div className="flex items-center text-muted-foreground">
                        <Activity className="mr-2 h-4 w-4" />
                        {mission.vehicle_model}
                      </div>
                      <div className="flex items-center text-muted-foreground">
                        <Calendar className="mr-2 h-4 w-4" />
                        {mission.simulation_run_count} runs
                      </div>
                    </div>
                  </CardContent>
                  <CardFooter className="flex gap-2">
                    <Button
                      variant="default"
                      className="flex-1"
                      onClick={() => router.push(`/orgs/${orgId}/projects/${projectId}/missions/${mission.id}`)}
                    >
                      Open
                    </Button>
                    <Button variant="outline" size="icon" onClick={() => handleDeleteMission(mission.id)}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </CardFooter>
                </Card>
              ))}
            </div>
          ) : (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-16">
                <Rocket className="h-16 w-16 text-muted-foreground/20 mb-4" />
                <h3 className="text-lg font-semibold mb-2">No missions yet</h3>
                <p className="text-muted-foreground text-center mb-6 max-w-sm">
                  Create your first mission to configure vehicle, sensors, and waypoints for simulation.
                </p>
                <Button onClick={() => setShowCreateDialog(true)}>
                  <Plus className="mr-2 h-4 w-4" />
                  Create Your First Mission
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Create Mission Dialog */}
      {showCreateDialog && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <Card className="w-full max-w-lg">
            <form onSubmit={handleCreateMission}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>New Mission</CardTitle>
                  <button type="button" onClick={() => setShowCreateDialog(false)} className="text-slate-400 hover:text-slate-600">
                    <X className="h-5 w-5" />
                  </button>
                </div>
                <CardDescription>Configure a new navigation mission</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {createError && (
                  <div className="rounded-md bg-red-50 dark:bg-red-950 p-3 text-sm text-red-800 dark:text-red-200">
                    {createError}
                  </div>
                )}
                <div className="space-y-2">
                  <Label htmlFor="mission-name">Mission Name *</Label>
                  <Input
                    id="mission-name"
                    value={newMissionName}
                    onChange={(e) => setNewMissionName(e.target.value)}
                    placeholder="e.g., Bathymetric Survey"
                    required
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="mission-desc">Description</Label>
                  <textarea
                    id="mission-desc"
                    value={newMissionDesc}
                    onChange={(e) => setNewMissionDesc(e.target.value)}
                    rows={3}
                    className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    placeholder="Mission objectives..."
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="vehicle-model">Vehicle Model</Label>
                  <select
                    id="vehicle-model"
                    value={newVehicleModel}
                    onChange={(e) => setNewVehicleModel(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <option value="generic-auv">Generic AUV</option>
                    <option value="REMUS-100">REMUS-100</option>
                    <option value="REMUS-6000">REMUS-6000</option>
                    <option value="Bluefin-21">Bluefin-21</option>
                    <option value="VideoRay Pro 4">VideoRay Pro 4</option>
                  </select>
                </div>
              </CardContent>
              <CardFooter className="flex gap-3">
                <Button type="submit" disabled={isCreating} className="bg-blue-600 hover:bg-blue-700">
                  {isCreating ? 'Creating...' : 'Create Mission'}
                </Button>
                <Button type="button" variant="outline" onClick={() => setShowCreateDialog(false)}>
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
