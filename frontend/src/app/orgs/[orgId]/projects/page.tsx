'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Plus, Search, FolderGit2, Calendar, Users, Trash2, Edit } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { API_ENDPOINTS, apiGet, apiDelete, handleAPIError } from '@/lib/api-config';

interface Project {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  mission_count: number;
  simulation_count: number;
}

const PAGE_SIZE = 20;

export default function ProjectsPage() {
  const { user, isLoading, sessionError } = useAuth();
  const { orgId } = useParams<{ orgId: string }>();
  if (isLoading) return <p role="status" className="py-20 text-center text-ink-muted">Checking your account…</p>;
  if (!user) return (
    <div className="mx-auto max-w-lg px-4 py-16">
      <Card className="p-6">
        <h1 className="text-xl font-bold text-ink">Projects</h1>
        {sessionError && <p className="mt-2 text-red-700" role="alert">{sessionError}</p>}
        <p className="mt-2 mb-5 text-ink-body">Sign in to view projects for this organization.</p>
        <Button asChild><Link href="/login">Sign In</Link></Button>
      </Card>
    </div>
  );
  return <ProjectList key={`${user.id}-${orgId}`} userId={user.id} orgId={orgId} />;
}

function ProjectList({ userId, orgId }: { userId: number; orgId: string }) {
  const router = useRouter();
  const client = useQueryClient();
  const [searchQuery, setSearchQuery] = useState('');
  const [page, setPage] = useState(0);
  const query = useQuery({
    queryKey: ['account', userId, 'organization', orgId, 'projects', page],
    queryFn: ({ signal }) => apiGet<Project[]>(
      `${API_ENDPOINTS.PROJECTS.LIST(orgId)}?skip=${page * PAGE_SIZE}&limit=${PAGE_SIZE + 1}`,
      { signal, cache: 'no-store' },
    ),
    staleTime: 0,
    retry: false,
  });
  const projects = query.data?.slice(0, PAGE_SIZE) ?? [];
  const hasNext = (query.data?.length ?? 0) > PAGE_SIZE;
  const paginated = page > 0 || hasNext;
  const term = searchQuery.trim().toLowerCase();
  const filteredProjects = projects.filter(project =>
    project.name.toLowerCase().includes(term) || (project.description ?? '').toLowerCase().includes(term)
  );

  const remove = useMutation({
    mutationFn: (projectId: number) => apiDelete(API_ENDPOINTS.PROJECTS.DELETE(orgId, projectId)),
    retry: false,
    onSuccess: () => client.invalidateQueries({ queryKey: ['account', userId] }),
  });

  const handleDeleteProject = (projectId: number) => {
    if (confirm('Delete this project and all its missions and runs? This cannot be undone.')) {
      remove.mutate(projectId);
    }
  };

  if (query.isPending) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent mx-auto"></div>
          <p className="mt-4 text-ink-muted">Loading projects...</p>
        </div>
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <div className="w-16 h-16 bg-red-50 rounded-full flex items-center justify-center mx-auto mb-4">
              <svg className="w-8 h-8 text-red-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
            <h3 className="text-lg font-medium text-ink mb-2">Error Loading Projects</h3>
            <p className="text-ink-muted mb-4" role="alert">{handleAPIError(query.error)}</p>
            <Button variant="outline" className="m-1" onClick={() => void query.refetch()}>Try Again</Button>
            <Button onClick={() => router.push(`/orgs/${orgId}/dashboard`)}>Back to Dashboard</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      {/* Page Header */}
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/dashboard`} aria-label="Back to dashboard" className="text-ink-muted hover:text-ink-body">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                  </svg>
                </Link>
                <h1 className="text-2xl font-bold text-ink">Projects</h1>
              </div>
              <p className="text-ink-body">
                Manage your AUV navigation and communications projects
              </p>
            </div>
            <div className="flex items-center gap-3">
              <Button
                className="bg-accent hover:bg-accent-hover"
                onClick={() => router.push(`/orgs/${orgId}/projects/new`)}
              >
                <Plus className="mr-2 h-4 w-4" />
                New Project
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* Search Bar */}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            aria-label="Search projects"
            placeholder={paginated ? 'Filter projects on this page…' : 'Search projects…'}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-10"
          />
        </div>

        {remove.isError && <p role="alert" className="text-sm text-red-700">{handleAPIError(remove.error)}</p>}
        {/* Projects Grid */}
        {filteredProjects.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredProjects.map((project) => (
              <Card key={project.id} className="flex flex-col hover:shadow-none border border-rule transition-shadow">
                <CardHeader>
                  <div className="flex items-start justify-between">
                    <FolderGit2 className="h-8 w-8 text-primary" />
                  </div>
                  <CardTitle className="mt-4 break-words">{project.name}</CardTitle>
                  <CardDescription className="line-clamp-2 break-words">
                    {project.description || 'No description provided'}
                  </CardDescription>
                </CardHeader>

                <CardContent className="flex-1">
                  <div className="space-y-2 text-sm">
                    <div className="flex items-center text-muted-foreground">
                      <Calendar className="mr-2 h-4 w-4" />
                      Created {new Date(project.created_at).toLocaleDateString()}
                    </div>
                    <div className="flex items-center text-muted-foreground">
                      <Users className="mr-2 h-4 w-4" />
                      {project.mission_count} missions, {project.simulation_count} simulations
                    </div>
                  </div>
                </CardContent>

                <CardFooter className="flex gap-2">
                  <Button
                    variant="default"
                    className="flex-1"
                    onClick={() => router.push(`/orgs/${orgId}/projects/${project.id}`)}
                  >
                    Open
                  </Button>
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label={`Edit ${project.name}`}
                    onClick={() => router.push(`/orgs/${orgId}/projects/${project.id}/edit`)}
                  >
                    <Edit className="h-4 w-4" />
                  </Button>
                  <Button
                    variant="outline"
                    size="icon"
                    aria-label={`Delete ${project.name}`}
                    disabled={remove.isPending}
                    onClick={() => handleDeleteProject(project.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </CardFooter>
              </Card>
            ))}
          </div>
        ) : (
          <Card>
            <CardContent className="flex flex-col items-center justify-center py-16">
              <FolderGit2 className="h-16 w-16 text-muted-foreground/20 mb-4" />
              <h3 className="text-lg font-semibold mb-2">
                {term ? 'No projects found' : page ? 'No more projects' : 'No projects yet'}
              </h3>
              <p className="text-muted-foreground text-center mb-6 max-w-sm">
                {term
                  ? `No matches${paginated ? ' on this page' : ''}. Try another search term.`
                  : page ? 'Return to the previous page.' : 'Create a project to organize missions and simulation runs.'}
              </p>
              {!term && page === 0 && (
                <Button onClick={() => router.push(`/orgs/${orgId}/projects/new`)}>
                  <Plus className="mr-2 h-4 w-4" />
                  Create Your First Project
                </Button>
              )}
            </CardContent>
          </Card>
        )}

        {(projects.length > 0 || paginated) && (
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-ink-muted border-t border-rule pt-4">
            <span>Showing {filteredProjects.length} of {projects.length} projects{paginated ? ' on this page' : ''}</span>
            {paginated && (
              <nav aria-label="Project pages" className="flex flex-wrap items-center gap-3">
                <Button variant="outline" disabled={page === 0 || query.isFetching} onClick={() => setPage(page - 1)}>
                  Previous
                </Button>
                Page {page + 1}
                <Button variant="outline" disabled={!hasNext || query.isFetching} onClick={() => setPage(page + 1)}>
                  Next
                </Button>
              </nav>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
