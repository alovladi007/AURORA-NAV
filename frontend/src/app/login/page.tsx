'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';
import { handleAPIError } from '@/lib/api-config';

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  // Demo deployment convenience: pre-fill the seeded admin credentials.
  // Remove the defaults (and DEMO_ACCOUNTS below) before any real launch.
  const [email, setEmail] = useState('admin@aurora-nav.example.com');
  const [password, setPassword] = useState('admin123');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await login(email, password);
      router.push('/orgs');
    } catch (err) {
      setError(handleAPIError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-paper px-4">
      <div className="max-w-md w-full bg-surface rounded-lg shadow-none border border-rule p-8">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-ink mb-2">
            AURORA-NAV
          </h1>
          <p className="text-ink-body">
            Sign in to your account
          </p>
        </div>

        <div className="mb-6 rounded-md bg-accent-soft p-3 text-xs text-accent">
          <div className="font-semibold mb-1">Demo mode — credentials pre-filled</div>
          <div className="flex flex-wrap gap-2 mt-2">
            {[
              { label: 'Admin', email: 'admin@aurora-nav.example.com', password: 'admin123' },
              { label: 'Researcher', email: 'researcher@aurora-nav.example.com', password: 'research123' },
              { label: 'Operator', email: 'operator@aurora-nav.example.com', password: 'operator123' },
            ].map((acct) => (
              <button
                key={acct.label}
                type="button"
                onClick={() => { setEmail(acct.email); setPassword(acct.password); }}
                className="rounded border border-blue-300 px-2 py-1 hover:bg-accent-soft"
              >
                {acct.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6">
          {error && (
            <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg">
              {error}
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-sm font-medium text-ink-body mb-2">
              Email Address
            </label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full px-4 py-2 border border-rule rounded-lg focus:ring-2 focus:ring-accent focus:border-transparent"
              placeholder="you@example.com"
            />
          </div>

          <div>
            <label htmlFor="password" className="block text-sm font-medium text-ink-body mb-2">
              Password
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="w-full px-4 py-2 border border-rule rounded-lg focus:ring-2 focus:ring-accent focus:border-transparent"
              placeholder="••••••••"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-accent hover:bg-accent-hover disabled:bg-blue-400 text-white font-semibold py-3 rounded-lg transition-colors"
          >
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        <div className="mt-6 text-center">
          <p className="text-sm text-ink-body">
            Don't have an account?{' '}
            <Link href="/signup" className="text-accent hover:underline font-medium">
              Sign up
            </Link>
          </p>
        </div>
        <p className="mt-8 text-center text-xs text-ink-faint">
          An{' '}
          <a
            href="https://alovladi007.github.io/ATLAS-Advanced-Technology-Labs-for-Applied-Sciences/platform/"
            target="_blank"
            rel="noopener noreferrer"
            className="underline underline-offset-2 hover:text-accent"
          >
            ATLAS Robotics &amp; Sensors
          </a>{' '}
          product
        </p>
      </div>
    </div>
  );
}
