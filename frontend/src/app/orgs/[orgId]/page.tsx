/**
 * Organization dashboard page.
 * Shows overview of projects and recent activity.
 */
'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import { useRouter, useParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { API_ENDPOINTS, apiGet } from '@/lib/api-config';
import { useAuth } from '@/lib/auth-context';

interface OrganizationSummary {
  name: string;
  project_count: number;
  member_count: number;
  billing_tier: string;
}

interface ProjectSummary {
  id: number;
  name: string;
  description: string | null;
  mission_count: number;
  simulation_count: number;
}

export default function OrganizationDashboard() {
  const router = useRouter();
  const { orgId } = useParams<{ orgId: string }>();
  const { user, isLoading: authLoading, logout } = useAuth();
  const enabled = !!user && !authLoading && /^\d+$/.test(orgId);

  const { data: organization, isLoading: orgLoading, isError: orgError } = useQuery({
    queryKey: ['account', user?.id, 'organization', orgId],
    staleTime: 0,
    queryFn: ({ signal }) => apiGet<OrganizationSummary>(API_ENDPOINTS.ORGANIZATIONS.GET(orgId), { signal, cache: 'no-store' }),
    enabled,
    retry: false,
  });

  const { data: projects, isLoading: projectsLoading, isError: projectsError } = useQuery({
    queryKey: ['account', user?.id, 'organization', orgId, 'projects-preview'],
    staleTime: 0,
    queryFn: ({ signal }) => apiGet<ProjectSummary[]>(API_ENDPOINTS.PROJECTS.LIST(orgId), { signal, cache: 'no-store' }),
    enabled,
    retry: false,
  });

  useEffect(() => {
    if (!authLoading && !user) {
      router.push('/login');
    }
  }, [user, authLoading, router]);

  if (authLoading || orgLoading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-16 w-16 border-b-2 border-accent"></div>
      </div>
    );
  }

  if (orgError || projectsError || !organization) {
    return (
      <div className="p-8 text-center">
        <p role="alert" className="mb-4 text-red-700">Unable to load this organization.</p>
        <Link href="/orgs" className="text-accent underline">Back to Organizations</Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      {/* Header */}
      <nav className="bg-surface shadow">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-wrap gap-3 justify-between py-4">
            <div className="flex min-w-0 items-center space-x-4">
              <button
                onClick={() => router.push('/orgs')}
                className="text-sm text-ink-muted hover:text-ink-body"
              >
                ← Back
              </button>
              <h1 className="min-w-0 break-words text-2xl font-bold text-accent">
                {organization?.name}
              </h1>
            </div>
            <div className="flex min-w-0 items-center space-x-4">
              <span className="min-w-0 break-words text-sm text-ink-body">
                {user?.first_name} {user?.last_name}
              </span>
              <button
                onClick={logout}
                className="px-4 py-2 text-sm font-medium text-ink-body hover:text-ink"
              >
                Logout
              </button>
            </div>
          </div>
        </div>
      </nav>

      {/* Content */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Stats */}
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-3 mb-8">
          <div className="bg-surface overflow-hidden shadow rounded-lg">
            <div className="p-5">
              <div className="flex items-center">
                <div className="flex-1">
                  <dt className="text-sm font-medium text-ink-muted truncate">
                    Total Projects
                  </dt>
                  <dd className="mt-1 text-3xl font-semibold text-ink">
                    {organization.project_count}
                  </dd>
                </div>
              </div>
            </div>
          </div>

          <div className="bg-surface overflow-hidden shadow rounded-lg">
            <div className="p-5">
              <div className="flex items-center">
                <div className="flex-1">
                  <dt className="text-sm font-medium text-ink-muted truncate">
                    Team Members
                  </dt>
                  <dd className="mt-1 text-3xl font-semibold text-ink">
                    {organization.member_count}
                  </dd>
                </div>
              </div>
            </div>
          </div>

          <div className="bg-surface overflow-hidden shadow rounded-lg">
            <div className="p-5">
              <div className="flex items-center">
                <div className="flex-1">
                  <dt className="text-sm font-medium text-ink-muted truncate">
                    Billing Tier
                  </dt>
                  <dd className="mt-1 text-3xl font-semibold text-ink capitalize">
                    {organization.billing_tier}
                  </dd>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="mb-5 flex flex-wrap gap-5 text-sm text-accent underline">
          <Link href={`/orgs/${orgId}/dashboard`}>Open dashboard</Link>
          <Link href={`/orgs/${orgId}/projects`}>View all projects</Link>
        </div>

        {/* Projects Section */}
        <div className="mb-6 flex flex-wrap gap-3 justify-between items-center">
          <h2 className="text-2xl font-bold text-ink">Projects</h2>
          <button
            onClick={() => router.push(`/orgs/${orgId}/projects/new`)}
            className="inline-flex items-center px-4 py-2 border border-transparent text-sm font-medium rounded-md shadow-sm text-white bg-accent hover:bg-accent-hover"
          >
            + New Project
          </button>
        </div>

        {projectsLoading ? (
          <div className="flex justify-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent"></div>
          </div>
        ) : projects && projects.length > 0 ? (
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((project) => (
              <Link
                key={project.id}
                href={`/orgs/${orgId}/projects/${project.id}`}
                className="bg-surface overflow-hidden shadow rounded-lg hover:border-rule-strong transition-shadow cursor-pointer"
              >
                <div className="p-6">
                  <h3 className="text-lg font-medium text-ink truncate">
                    {project.name}
                  </h3>
                  {project.description && (
                    <p className="mt-2 text-sm text-ink-muted line-clamp-2">
                      {project.description}
                    </p>
                  )}
                  <div className="mt-4 flex items-center justify-between text-sm text-ink-muted">
                    <span>{project.mission_count} missions</span>
                    <span>{project.simulation_count} simulations</span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        ) : (
          <div className="bg-surface shadow rounded-lg p-8 text-center">
            <p className="text-ink-muted mb-4">
              No projects yet. Create your first project to get started.
            </p>
            <button
              onClick={() => router.push(`/orgs/${orgId}/projects/new`)}
              className="inline-flex items-center px-4 py-2 border border-transparent text-sm font-medium rounded-md shadow-sm text-white bg-accent hover:bg-accent-hover"
            >
              Create Project
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
