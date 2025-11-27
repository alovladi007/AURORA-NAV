/**
 * Login page disabled - redirects to home page.
 * Authentication is optional; simulations work without login.
 */
'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';

export default function LoginPage() {
  const router = useRouter();

  // Always redirect to home - login page is disabled
  useEffect(() => {
    router.replace('/');
  }, [router]);

  return null;
}
