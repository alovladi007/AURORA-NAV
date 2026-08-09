'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, UserPlus, Users, Trash2, X, Shield } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, apiPost, apiPatch, apiDelete, handleAPIError } from '@/lib/api-config';

interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
}

interface Membership {
  id: number;
  user_id: number;
  organization_id: number;
  role: 'admin' | 'engineer' | 'viewer';
  created_at: string;
  user: User;
}

const ROLES = [
  { value: 'admin', label: 'Admin', desc: 'Manage organization, members, settings' },
  { value: 'engineer', label: 'Engineer', desc: 'Create/edit projects, run simulations' },
  { value: 'viewer', label: 'Viewer', desc: 'Read-only access' },
];

export default function MembersPage() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [members, setMembers] = useState<Membership[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showAddDialog, setShowAddDialog] = useState(false);
  const [newUserId, setNewUserId] = useState('');
  const [newRole, setNewRole] = useState<'admin' | 'engineer' | 'viewer'>('engineer');
  const [isAdding, setIsAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated) fetchMembers();
  }, [orgId, isAuthenticated, authLoading]);

  const fetchMembers = async () => {
    try {
      const data = await apiGet<Membership[]>(`/api/v1/organizations/${orgId}/members`);
      setMembers(data);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    const userId = parseInt(newUserId, 10);
    if (!userId) {
      setAddError('Valid user ID is required');
      return;
    }
    setIsAdding(true);
    setAddError(null);
    try {
      await apiPost(`/api/v1/organizations/${orgId}/members`, {
        user_id: userId,
        organization_id: parseInt(orgId, 10),
        role: newRole,
      });
      setShowAddDialog(false);
      setNewUserId('');
      setNewRole('engineer');
      fetchMembers();
    } catch (err) {
      setAddError(handleAPIError(err));
    } finally {
      setIsAdding(false);
    }
  };

  const handleRoleChange = async (membershipId: number, role: string) => {
    try {
      await apiPatch(`/api/v1/organizations/${orgId}/members/${membershipId}`, { role });
      fetchMembers();
    } catch (err) {
      alert(`Failed to update role: ${handleAPIError(err)}`);
    }
  };

  const handleRemove = async (membershipId: number) => {
    if (!confirm('Remove this member from the organization?')) return;
    try {
      await apiDelete(`/api/v1/organizations/${orgId}/members/${membershipId}`);
      fetchMembers();
    } catch (err) {
      alert(`Failed to remove member: ${handleAPIError(err)}`);
    }
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'admin': return 'bg-paper-sunk text-ink border border-rule';
      case 'engineer': return 'bg-accent-soft text-accent border border-rule';
      case 'viewer': return 'bg-paper-alt text-ink-muted border border-rule';
      default: return 'bg-paper-alt text-ink-muted border border-rule';
    }
  };

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-accent"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      <div className="bg-surface border-b border-rule">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/dashboard`} className="text-ink-muted hover:text-ink-body">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="text-2xl font-bold text-ink">Team Members</h1>
              </div>
              <p className="text-ink-body">Manage organization members and their roles</p>
            </div>
            <Button className="bg-accent hover:bg-accent-hover" onClick={() => setShowAddDialog(true)}>
              <UserPlus className="mr-2 h-4 w-4" />
              Add Member
            </Button>
          </div>
        </div>
      </div>

      <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {error ? (
          <Card><CardContent className="p-6 text-center text-red-700">{error}</CardContent></Card>
        ) : members.length > 0 ? (
          <Card>
            <CardContent className="p-0">
              <div className="divide-y divide-rule">
                {members.map((m) => (
                  <div key={m.id} className="flex items-center justify-between p-4 hover:bg-paper">
                    <div className="flex items-center gap-4">
                      <div className="w-10 h-10 rounded-full bg-ink flex items-center justify-center text-white font-bold">
                        {(m.user?.full_name || m.user?.email || '?').charAt(0).toUpperCase()}
                      </div>
                      <div>
                        <div className="font-medium text-sm">{m.user?.full_name || 'Unknown'}</div>
                        <div className="text-xs text-muted-foreground">{m.user?.email}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <Badge className={getRoleColor(m.role)}>{m.role}</Badge>
                      <select
                        value={m.role}
                        onChange={(e) => handleRoleChange(m.id, e.target.value)}
                        className="h-8 rounded-md border border-input bg-background px-2 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                      </select>
                      <Button variant="outline" size="icon" onClick={() => handleRemove(m.id)}>
                        <Trash2 className="h-4 w-4" />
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
              <Users className="h-16 w-16 text-muted-foreground/20 mb-4" />
              <h3 className="text-lg font-semibold mb-2">No members yet</h3>
              <p className="text-muted-foreground text-center mb-6 max-w-sm">
                Add team members and assign roles to collaborate on projects.
              </p>
              <Button onClick={() => setShowAddDialog(true)}>
                <UserPlus className="mr-2 h-4 w-4" />
                Add First Member
              </Button>
            </CardContent>
          </Card>
        )}
      </div>

      {showAddDialog && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <Card className="w-full max-w-lg">
            <form onSubmit={handleAddMember}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Add Member</CardTitle>
                  <button type="button" onClick={() => setShowAddDialog(false)} className="text-ink-muted hover:text-ink-body">
                    <X className="h-5 w-5" />
                  </button>
                </div>
                <CardDescription>Add an existing user to this organization by their user ID</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {addError && (
                  <div className="rounded-md bg-red-50 p-3 text-sm text-red-800">{addError}</div>
                )}
                <div className="space-y-2">
                  <Label htmlFor="user-id">User ID</Label>
                  <Input id="user-id" type="number" value={newUserId} onChange={(e) => setNewUserId(e.target.value)} placeholder="e.g., 2" required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="role">Role</Label>
                  <select
                    id="role"
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value as any)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label} — {r.desc}</option>)}
                  </select>
                </div>
              </CardContent>
              <CardFooter className="flex gap-3">
                <Button type="submit" disabled={isAdding} className="bg-accent hover:bg-accent-hover">
                  {isAdding ? 'Adding...' : 'Add Member'}
                </Button>
                <Button type="button" variant="outline" onClick={() => setShowAddDialog(false)}>Cancel</Button>
              </CardFooter>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
