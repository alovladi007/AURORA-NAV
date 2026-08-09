/**
 * Organizations list page.
 * Shows all organizations the user has access to.
 * Works without authentication - shows demo content for unauthenticated users.
 */
'use client';

import { Building2, FolderGit2, Users, FlaskConical } from 'lucide-react';

import { useRouter } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { organizationsApi } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';

interface Organization {
  id: number;
  name: string;
  description: string;
  billing_tier: string;
  project_count: number;
  member_count: number;
  simulation_count: number;
}

// Demo organizations for unauthenticated users
const DEMO_ORGANIZATIONS: Organization[] = [
  {
    id: 1,
    name: 'AURORA Research Lab',
    description: 'Primary AUV navigation research and development',
    billing_tier: 'Enterprise',
    project_count: 12,
    member_count: 8,
    simulation_count: 156,
  },
  {
    id: 2,
    name: 'Deep Sea Exploration',
    description: 'Underwater vehicle communications testing',
    billing_tier: 'Professional',
    project_count: 5,
    member_count: 4,
    simulation_count: 42,
  },
  {
    id: 3,
    name: 'Academic Partners',
    description: 'University collaboration projects',
    billing_tier: 'Free',
    project_count: 3,
    member_count: 15,
    simulation_count: 28,
  },
];

export default function OrganizationsPage() {
  const router = useRouter();
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const { data: organizations = [], isLoading, error } = useQuery({
    queryKey: ['organizations'],
    queryFn: async () => {
      const response = await organizationsApi.list();
      return response.data as Organization[];
    },
    enabled: isAuthenticated,
  });

  // Use demo data if not authenticated
  const displayOrgs = isAuthenticated ? organizations : DEMO_ORGANIZATIONS;
  const showLoading = authLoading || (isAuthenticated && isLoading);

  return (
    <div className="min-h-screen bg-paper">
      {/* Page Header */}
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between">
            <div>
              <h1 className="text-3xl font-bold text-ink">
                Organizations
              </h1>
              <p className="mt-2 text-ink-body">
                Manage your organizations, projects, and simulation runs
              </p>
            </div>
            <div className="mt-4 md:mt-0 flex items-center space-x-3">
              <Button className="bg-accent hover:bg-accent-hover">
                <svg className="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                </svg>
                New Organization
              </Button>
            </div>
          </div>
        </div>
      </div>

      {/* Content */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Stats Overview */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
          {[
            { label: 'Organizations', value: displayOrgs.length, icon: <Building2 className="h-5 w-5" /> },
            { label: 'Total Projects', value: displayOrgs.reduce((sum, o) => sum + (o.project_count || 0), 0), icon: <FolderGit2 className="h-5 w-5" /> },
            { label: 'Team Members', value: displayOrgs.reduce((sum, o) => sum + (o.member_count || 0), 0), icon: <Users className="h-5 w-5" /> },
            { label: 'Simulations', value: displayOrgs.reduce((sum, o) => sum + (o.simulation_count || 0), 0), icon: <FlaskConical className="h-5 w-5" /> },
          ].map((stat, idx) => (
            <Card key={idx}>
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-ink-muted">{stat.label}</p>
                    <p className="text-2xl font-bold text-ink">{stat.value}</p>
                  </div>
                  <span className="text-ink-muted">{stat.icon}</span>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        {/* Organizations Grid */}
        {showLoading ? (
          <div className="flex items-center justify-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent"></div>
          </div>
        ) : isAuthenticated && error ? (
          <Card className="text-center py-12">
            <CardContent>
              <div className="w-16 h-16 bg-red-50 rounded-full flex items-center justify-center mx-auto mb-4">
                <svg className="w-8 h-8 text-red-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                </svg>
              </div>
              <h3 className="text-lg font-medium text-ink mb-2">
                Error loading organizations
              </h3>
              <p className="text-ink-muted mb-6">
                {error instanceof Error ? error.message : 'An unexpected error occurred'}
              </p>
              <Button onClick={() => window.location.reload()}>Try Again</Button>
            </CardContent>
          </Card>
        ) : displayOrgs.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {displayOrgs.map((org) => (
              <Card
                key={org.id}
                className="cursor-pointer hover:shadow-none border border-rule transition-shadow"
                onClick={() => router.push(`/orgs/${org.id}/dashboard`)}
              >
                <CardHeader>
                  <div className="flex items-start justify-between">
                    <div className="w-12 h-12 bg-ink rounded-lg flex items-center justify-center text-white font-bold text-lg">
                      {org.name.charAt(0)}
                    </div>
                    <Badge
                      variant="secondary"
                      className={
                        org.billing_tier === 'Enterprise'
                          ? 'bg-paper-sunk text-ink'
                          : org.billing_tier === 'Professional'
                          ? 'bg-accent-soft text-accent'
                          : 'bg-emerald-50 text-emerald-700'
                      }
                    >
                      {org.billing_tier}
                    </Badge>
                  </div>
                  <CardTitle className="mt-4">{org.name}</CardTitle>
                  <CardDescription>{org.description}</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="flex items-center justify-between text-sm">
                    <div className="flex items-center gap-4">
                      <span className="flex items-center gap-1 text-ink-muted">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
                        </svg>
                        {org.project_count} projects
                      </span>
                      <span className="flex items-center gap-1 text-ink-muted">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z" />
                        </svg>
                        {org.member_count} members
                      </span>
                    </div>
                    <svg className="w-5 h-5 text-ink-muted" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                    </svg>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        ) : (
          <Card className="text-center py-12">
            <CardContent>
              <div className="w-16 h-16 bg-paper-alt rounded-full flex items-center justify-center mx-auto mb-4">
                <svg className="w-8 h-8 text-ink-muted" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
                </svg>
              </div>
              <h3 className="text-lg font-medium text-ink mb-2">
                No organizations yet
              </h3>
              <p className="text-ink-muted mb-6">
                Create your first organization to start managing projects and simulations.
              </p>
              <Button className="bg-accent hover:bg-accent-hover">
                Create Organization
              </Button>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
