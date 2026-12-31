'use client';

import { FormEvent, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, ChevronRight, FolderGit2, Plus, Users } from 'lucide-react';
import { API_ENDPOINTS, apiGet, apiPost, handleAPIError } from '@/lib/api-config';
import { useAuth } from '@/lib/auth-context';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface Organization {
  id: number;
  name: string;
  slug: string;
  billing_tier: string;
  project_count: number;
  member_count: number;
}

const PAGE_SIZE = 20;

function suggestSlug(name: string) {
  return name.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').slice(0, 100).replace(/^-|-$/g, '');
}

function OrganizationForm({ userId, onCancel }: { userId: number; onCancel: () => void }) {
  const router = useRouter();
  const client = useQueryClient();
  const [name, setName] = useState('');
  const [customSlug, setCustomSlug] = useState<string | null>(null);
  const slug = customSlug ?? suggestSlug(name);
  const valid = Boolean(name.trim()) && /^[a-z0-9-]{1,100}$/.test(slug);
  const create = useMutation({
    mutationFn: (payload: { name: string; slug: string }) =>
      apiPost<{ id: number }>(API_ENDPOINTS.ORGANIZATIONS.CREATE, payload),
    retry: false,
  });
  const busy = create.isPending || create.isSuccess;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !valid) return;
    create.mutate({ name: name.trim(), slug }, {
      // A per-call callback cannot redirect an account that signed in later.
      onSuccess: ({ id }) => {
        void client.invalidateQueries({ queryKey: ['account', userId, 'organizations'] });
        router.push(`/orgs/${id}/dashboard`);
      },
    });
  }

  return (
    <Card className="mb-6 border-rule" id="new-organization">
      <CardHeader>
        <CardTitle>Create an organization</CardTitle>
        <CardDescription>You’ll be its first administrator. You can add team members from the dashboard.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="organization-name">Organization name</Label>
              <Input id="organization-name" autoFocus required maxLength={255} disabled={busy}
                value={name} autoComplete="organization" placeholder="Coastal Research Group"
                onChange={event => { setName(event.target.value); if (create.isError) create.reset(); }} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="organization-slug">Organization slug</Label>
              <Input id="organization-slug" required maxLength={100} disabled={busy}
                aria-describedby="slug-help" value={slug} autoCapitalize="none" spellCheck={false}
                placeholder="coastal-research-group"
                onChange={event => { setCustomSlug(event.target.value.toLowerCase()); if (create.isError) create.reset(); }} />
              <p className="text-xs text-ink-muted" id="slug-help">
                Choose a unique identifier using lowercase letters, numbers and hyphens.
              </p>
            </div>
          </div>
          {create.isError && <p role="alert" className="break-words text-sm text-red-700">{handleAPIError(create.error)}</p>}
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button type="submit" disabled={busy || !valid} className="bg-accent text-white hover:bg-accent-hover">
              {create.isPending ? 'Creating…' : create.isSuccess ? 'Opening dashboard…' : 'Create Organization'}
            </Button>
            <Button type="button" variant="outline" disabled={busy} onClick={onCancel}>Cancel</Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

function OrganizationList({ userId }: { userId: number }) {
  const [creating, setCreating] = useState(false);
  const [page, setPage] = useState(0);
  const query = useQuery({
    queryKey: ['account', userId, 'organizations', page],
    queryFn: ({ signal }) => apiGet<Organization[]>(
      `${API_ENDPOINTS.ORGANIZATIONS.LIST}?skip=${page * PAGE_SIZE}&limit=${PAGE_SIZE + 1}`,
      { signal, cache: 'no-store' },
    ),
    staleTime: 0,
    retry: false,
  });
  const organizations = query.data?.slice(0, PAGE_SIZE) ?? [];
  const hasNext = (query.data?.length ?? 0) > PAGE_SIZE;
  const paginated = page > 0 || hasNext;

  return (
    <div className="min-h-screen bg-paper">
      <div className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-3xl font-bold text-ink">Organizations</h1>
            <p className="mt-2 text-ink-body">Manage your organizations, projects and simulation runs.</p>
          </div>
          {!creating && (
            <Button className="bg-accent hover:bg-accent-hover text-white" onClick={() => setCreating(true)}>
              <Plus className="mr-2 h-4 w-4" aria-hidden /> New Organization
            </Button>
          )}
        </div>
      </div>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {creating && <OrganizationForm userId={userId} onCancel={() => setCreating(false)} />}
        {query.isPending ? (
          <p role="status" className="py-12 text-center text-ink-muted">Loading organizations…</p>
        ) : query.isError ? (
          <Card className="p-6 text-center">
            <p className="text-red-700 mb-4" role="alert">{handleAPIError(query.error)}</p>
            <Button onClick={() => void query.refetch()}>Try Again</Button>
          </Card>
        ) : organizations.length > 0 ? (
          <>
            {paginated && <p className="mb-3 text-sm text-ink-muted">Counts for this page</p>}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
              {[
                { label: 'Organizations', value: organizations.length, icon: Building2 },
                { label: 'Projects', value: organizations.reduce((sum, org) => sum + org.project_count, 0), icon: FolderGit2 },
                { label: 'Memberships', value: organizations.reduce((sum, org) => sum + org.member_count, 0), icon: Users },
              ].map(({ label, value, icon: Icon }) => (
                <Card key={label} className="flex items-center justify-between p-4">
                  <div>
                    <p className="text-sm text-ink-muted">{label}</p>
                    <p className="text-2xl font-bold text-ink">{value}</p>
                  </div>
                  <Icon className="h-5 w-5 text-ink-muted" aria-hidden />
                </Card>
              ))}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {organizations.map(org => (
                <Link key={org.id} href={`/orgs/${org.id}/dashboard`} className="min-w-0 rounded-lg focus-visible:ring-2 focus-visible:ring-accent">
                  <Card className="h-full border-rule hover:border-accent">
                    <CardHeader>
                      <div className="flex items-start justify-between">
                        <div aria-hidden className="w-12 h-12 bg-ink rounded-lg flex items-center justify-center text-white font-bold text-lg">
                          {Array.from(org.name)[0]}
                        </div>
                        <Badge variant="secondary" className="bg-accent-soft text-accent capitalize">{org.billing_tier}</Badge>
                      </div>
                      <CardTitle className="pt-3 break-words">{org.name}</CardTitle>
                      <CardDescription className="break-all">{org.slug}</CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-wrap items-center gap-3 text-sm text-ink-muted">
                      <span className="flex items-center gap-1">
                        <FolderGit2 className="w-4 h-4" aria-hidden />{org.project_count} {org.project_count === 1 ? 'project' : 'projects'}
                      </span>
                      <span className="flex items-center gap-1">
                        <Users className="w-4 h-4" aria-hidden />{org.member_count} {org.member_count === 1 ? 'member' : 'members'}
                      </span>
                      <ChevronRight aria-hidden className="ml-auto h-5 w-5" />
                    </CardContent>
                  </Card>
                </Link>
              ))}
            </div>
          </>
        ) : page > 0 ? (
          <p className="text-center text-ink-muted">No more organizations.</p>
        ) : !creating && (
          <Card className="text-center py-12 px-5">
            <Building2 aria-hidden className="w-10 h-10 mx-auto mb-4 text-accent" />
            <h2 className="text-lg font-medium text-ink mb-2">No organizations yet</h2>
            <p className="text-ink-muted mb-6">Create your first organization to start managing projects and simulations.</p>
            <Button className="bg-accent hover:bg-accent-hover text-white" onClick={() => setCreating(true)}>
              Create Organization
            </Button>
          </Card>
        )}
        {paginated && (
          <nav aria-label="Organization pages" className="mt-6 flex flex-wrap items-center justify-between gap-2">
            <Button variant="outline" disabled={!page || query.isFetching} onClick={() => setPage(page - 1)}>Previous</Button>
            <span className="text-sm text-ink-muted">Page {page + 1}</span>
            <Button variant="outline" disabled={!hasNext || query.isFetching} onClick={() => setPage(page + 1)}>Next</Button>
          </nav>
        )}
      </div>
    </div>
  );
}

export default function OrganizationsPage() {
  const { user, isLoading, sessionError } = useAuth();
  if (isLoading) return <p className="py-20 text-center text-ink-muted" role="status">Checking your account…</p>;
  if (user) return <OrganizationList key={user.id} userId={user.id} />;
  return (
    <div className="mx-auto max-w-lg px-4 py-16">
      <Card className="p-6 sm:p-8">
        <Building2 className="h-9 w-9 text-accent mb-4" aria-hidden />
        <h1 className="text-2xl font-bold text-ink">Your organizations</h1>
        {sessionError && <p className="mt-2 text-red-700" role="alert">{sessionError}</p>}
        <p className="mt-2 text-ink-body">Sign in to manage projects and simulation runs, or create an account to start a new organization.</p>
        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <Button asChild className="bg-accent hover:bg-accent-hover text-white"><Link href="/login">Sign In</Link></Button>
          <Button asChild variant="outline"><Link href="/signup">Create Account</Link></Button>
        </div>
        <Link href="/geoantilles" className="mt-5 inline-block text-sm text-accent underline">Browse public ocean archives</Link>
      </Card>
    </div>
  );
}
