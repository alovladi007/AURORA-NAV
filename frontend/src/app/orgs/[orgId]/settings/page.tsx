'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, Settings, AlertTriangle } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, apiPatch, apiDelete, handleAPIError } from '@/lib/api-config';

interface Organization {
  id: number;
  name: string;
  slug: string;
  billing_tier: 'free' | 'professional' | 'enterprise';
  created_at: string;
  project_count: number;
  member_count: number;
}

const TIERS = [
  { value: 'free', label: 'Free', desc: 'Basic simulations, 1 project' },
  { value: 'professional', label: 'Professional', desc: 'Unlimited projects, priority compute' },
  { value: 'enterprise', label: 'Enterprise', desc: 'SSO, dedicated support, custom limits' },
];

export default function OrgSettingsPage() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [org, setOrg] = useState<Organization | null>(null);
  const [name, setName] = useState('');
  const [tier, setTier] = useState('free');
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState('');

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated) fetchOrg();
  }, [orgId, isAuthenticated, authLoading]);

  const fetchOrg = async () => {
    try {
      const data = await apiGet<Organization>(`/api/v1/organizations/${orgId}`);
      setOrg(data);
      setName(data.name);
      setTier(data.billing_tier);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Organization name is required');
      return;
    }
    setIsSaving(true);
    setError(null);
    setSaveMessage(null);
    try {
      await apiPatch(`/api/v1/organizations/${orgId}`, {
        name: name.trim(),
        billing_tier: tier,
      });
      setSaveMessage('Settings saved');
      fetchOrg();
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!org || deleteConfirm !== org.name) return;
    setIsDeleting(true);
    try {
      await apiDelete(`/api/v1/organizations/${orgId}`);
      router.push('/orgs');
    } catch (err) {
      alert(`Failed to delete organization: ${handleAPIError(err)}`);
      setIsDeleting(false);
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent"></div>
      </div>
    );
  }

  if (!org) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <Card className="max-w-md">
          <CardContent className="p-6 text-center">
            <p className="text-ink-muted mb-4">{error || 'Organization not found'}</p>
            <Button onClick={() => router.push('/orgs')}>Back to Organizations</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      <div className="bg-surface border-b border-rule">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex items-center gap-3">
            <Link href={`/orgs/${orgId}/dashboard`} className="text-ink-muted hover:text-ink-body">
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <Settings className="w-6 h-6 text-ink-muted" />
            <h1 className="text-2xl font-bold text-ink">Organization Settings</h1>
          </div>
        </div>
      </div>

      <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* General settings */}
        <Card>
          <form onSubmit={handleSave}>
            <CardHeader>
              <CardTitle>General</CardTitle>
              <CardDescription>
                Organization slug: <code className="text-xs">{org.slug}</code> ·{' '}
                {org.project_count} projects · {org.member_count} members
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {error && (
                <div className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</div>
              )}
              {saveMessage && (
                <div className="rounded-md bg-green-50 p-3 text-sm text-emerald-700">{saveMessage}</div>
              )}
              <div className="space-y-2">
                <Label htmlFor="org-name">Organization Name</Label>
                <Input id="org-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={255} required />
              </div>
              <div className="space-y-2">
                <Label>Billing Tier</Label>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {TIERS.map((t) => (
                    <button
                      key={t.value}
                      type="button"
                      onClick={() => setTier(t.value)}
                      className={`text-left rounded-lg border p-3 transition-colors ${
                        tier === t.value
                          ? 'border-accent bg-accent-soft'
                          : 'border-rule hover:border-rule'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-sm">{t.label}</span>
                        {tier === t.value && <Badge className="bg-accent-soft text-accent border border-rule">current</Badge>}
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">{t.desc}</p>
                    </button>
                  ))}
                </div>
              </div>
            </CardContent>
            <CardFooter>
              <Button type="submit" disabled={isSaving} className="bg-accent hover:bg-accent-hover">
                {isSaving ? 'Saving...' : 'Save Changes'}
              </Button>
            </CardFooter>
          </form>
        </Card>

        {/* Danger zone */}
        <Card className="border-red-200">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-red-700">
              <AlertTriangle className="h-5 w-5" /> Danger Zone
            </CardTitle>
            <CardDescription>
              Deleting an organization permanently removes all its projects, missions,
              simulation runs, and memberships. This cannot be undone.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Label htmlFor="delete-confirm" className="text-sm">
              Type <strong>{org.name}</strong> to confirm deletion
            </Label>
            <Input
              id="delete-confirm"
              value={deleteConfirm}
              onChange={(e) => setDeleteConfirm(e.target.value)}
              placeholder={org.name}
            />
          </CardContent>
          <CardFooter>
            <Button
              variant="destructive"
              disabled={deleteConfirm !== org.name || isDeleting}
              onClick={handleDelete}
              className="bg-red-600 hover:bg-red-700 text-white"
            >
              {isDeleting ? 'Deleting...' : 'Delete Organization'}
            </Button>
          </CardFooter>
        </Card>
      </div>
    </div>
  );
}
