'use client';

import React, { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import Link from 'next/link';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ArrowLeft, ScrollText, Filter, RefreshCw } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiGet, handleAPIError } from '@/lib/api-config';

interface AuditLog {
  id: number;
  user_id: number | null;
  organization_id: number | null;
  action: string;
  resource_type: string | null;
  resource_id: number | null;
  details: Record<string, any> | null;
  ip_address: string | null;
  timestamp: string;
}

export default function AuditLogPage() {
  const params = useParams();
  const router = useRouter();
  const orgId = params.orgId as string;
  const { isAuthenticated, isLoading: authLoading } = useAuth();

  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [actions, setActions] = useState<string[]>([]);
  const [actionFilter, setActionFilter] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
      return;
    }
    if (isAuthenticated) {
      fetchActions();
      fetchLogs();
    }
  }, [orgId, isAuthenticated, authLoading]);

  useEffect(() => {
    if (isAuthenticated) fetchLogs();
  }, [actionFilter]);

  const fetchActions = async () => {
    try {
      const data = await apiGet<string[]>(`/api/v1/audit/actions`);
      setActions(data);
    } catch {
      // non-critical
    }
  };

  const fetchLogs = async () => {
    setIsLoading(true);
    try {
      const query = actionFilter ? `?action=${encodeURIComponent(actionFilter)}&limit=100` : '?limit=100';
      const data = await apiGet<AuditLog[]>(`/api/v1/audit/organizations/${orgId}/logs${query}`);
      setLogs(data);
      setError(null);
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setIsLoading(false);
    }
  };

  const getActionColor = (action: string) => {
    if (action.includes('login') || action.includes('logout')) return 'bg-blue-500/10 text-blue-500';
    if (action.includes('create')) return 'bg-green-500/10 text-green-500';
    if (action.includes('delete')) return 'bg-red-500/10 text-red-500';
    if (action.includes('update')) return 'bg-yellow-500/10 text-yellow-500';
    if (action.includes('simulation')) return 'bg-purple-500/10 text-purple-500';
    return 'bg-gray-500/10 text-gray-500';
  };

  if (authLoading) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-900 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-900">
      <div className="bg-white dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-2">
                <Link href={`/orgs/${orgId}/dashboard`} className="text-slate-500 hover:text-slate-700 dark:hover:text-slate-300">
                  <ArrowLeft className="w-5 h-5" />
                </Link>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Audit Log</h1>
              </div>
              <p className="text-slate-600 dark:text-slate-400">Track all actions across your organization</p>
            </div>
            <div className="flex items-center gap-3">
              <div className="relative">
                <Filter className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <select
                  value={actionFilter}
                  onChange={(e) => setActionFilter(e.target.value)}
                  className="h-10 pl-9 pr-4 rounded-md border border-input bg-background text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <option value="">All Actions</option>
                  {actions.map((a) => <option key={a} value={a}>{a}</option>)}
                </select>
              </div>
              <Button variant="outline" size="icon" onClick={fetchLogs}>
                <RefreshCw className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {error ? (
          <Card>
            <CardContent className="p-6 text-center">
              <p className="text-red-500 mb-2">{error}</p>
              <p className="text-sm text-muted-foreground">Audit log access requires admin role in this organization.</p>
            </CardContent>
          </Card>
        ) : isLoading ? (
          <div className="flex justify-center py-16">
            <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-600"></div>
          </div>
        ) : logs.length > 0 ? (
          <Card>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="border-b border-slate-200 dark:border-slate-700">
                    <tr className="text-left text-muted-foreground">
                      <th className="p-3 font-medium">Time</th>
                      <th className="p-3 font-medium">Action</th>
                      <th className="p-3 font-medium">Resource</th>
                      <th className="p-3 font-medium">User</th>
                      <th className="p-3 font-medium">IP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
                    {logs.map((log) => (
                      <tr key={log.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                        <td className="p-3 text-muted-foreground whitespace-nowrap">
                          {new Date(log.timestamp).toLocaleString()}
                        </td>
                        <td className="p-3">
                          <Badge className={getActionColor(log.action)}>{log.action}</Badge>
                        </td>
                        <td className="p-3">
                          {log.resource_type ? (
                            <span>{log.resource_type}{log.resource_id ? ` #${log.resource_id}` : ''}</span>
                          ) : (
                            <span className="text-muted-foreground">—</span>
                          )}
                        </td>
                        <td className="p-3 text-muted-foreground">
                          {log.user_id ? `User #${log.user_id}` : 'System'}
                        </td>
                        <td className="p-3 text-muted-foreground font-mono text-xs">
                          {log.ip_address || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardContent className="flex flex-col items-center justify-center py-16">
              <ScrollText className="h-16 w-16 text-muted-foreground/20 mb-4" />
              <h3 className="text-lg font-semibold mb-2">No audit entries</h3>
              <p className="text-muted-foreground text-center max-w-sm">
                {actionFilter ? `No "${actionFilter}" actions recorded yet.` : 'Activity will appear here as users interact with the platform.'}
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
