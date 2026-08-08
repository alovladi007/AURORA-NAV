'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';

/**
 * Legacy /dashboard route — the real dashboards live under
 * /orgs/[orgId]/dashboard. Redirect to the organization list.
 */
export default function DashboardRedirect() {
  const router = useRouter();
  useEffect(() => {
    router.replace('/orgs');
  }, [router]);
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-900">
      <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
    </div>
  );
}
