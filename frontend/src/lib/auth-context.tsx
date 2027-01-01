'use client';

import { createContext, useCallback, useContext, useEffect, useRef, useState, ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { apiPost, apiGet, setAuthToken, clearAuthToken, API_ENDPOINTS, APIError } from './api-config';

interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
  // Derived from full_name for display convenience
  first_name?: string;
  last_name?: string;
}

/** Populate first/last name from full_name for display components. */
function enrichUser(user: User): User {
  const parts = (user.full_name || '').trim().split(/\s+/);
  return { ...user, first_name: parts[0] || user.email, last_name: parts.slice(1).join(' ') };
}

interface AuthContextType {
  user: User | null;
  loading: boolean;
  sessionError: string | null;
  /** Convenience flags used across pages */
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  signup: (email: string, password: string, fullName: string) => Promise<void>;
  refreshToken: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState<string | null>(null);

  const client = useQueryClient();
  const revision = useRef(0);
  const accountId = useRef<number | null>(null);

  // Public research queries survive account changes. Never clear tokens when
  // invalidating a query or unmounting an account screen.
  const publish = useCallback((next: User | null) => {
    const id = next?.id ?? null;
    if (accountId.current !== id) {
      client.removeQueries({ queryKey: ['account'] });
      accountId.current = id;
    }
    setSessionError(null);
    setUser(next ? enrichUser(next) : null);
  }, [client]);

  const logout = useCallback(() => {
    revision.current++;
    clearAuthToken();
    publish(null);
    setLoading(false);
  }, [publish]);

  const refreshToken = useCallback(async () => {
    const request = revision.current;
    const refresh = localStorage.getItem('refresh_token');
    if (!refresh) throw new Error('No refresh token available');
    const current = () => revision.current === request && localStorage.getItem('refresh_token') === refresh;
    try {
      const response = await apiPost<{ access_token: string }>(
        API_ENDPOINTS.AUTH.REFRESH, { refresh_token: refresh }
      );
      if (current()) setAuthToken(response.access_token);
    } catch (error) {
      if (current() && error instanceof APIError && error.status === 401) logout();
      throw error;
    }
  }, [logout]);

  useEffect(() => {
    if (process.env.NEXT_PUBLIC_ENABLE_AUTH === 'false') {
      setLoading(false);
      return;
    }

    // Ignore outdated profile requests after sign-in, logout, tab changes or
    // React's development remount. A temporary API outage must preserve storage.
    const restore = async () => {
      const request = ++revision.current;
      setLoading(true);
      publish(null);
      let token = localStorage.getItem('access_token');
      const current = () => revision.current === request && localStorage.getItem('access_token') === token;
      try {
        if (!token) return;
        let profile: User;
        try {
          profile = await apiGet<User>(API_ENDPOINTS.AUTH.ME, { cache: 'no-store' });
        } catch (error) {
          if (!current()) return;
          if (!(error instanceof APIError) || error.status !== 401) throw error;
          if (!localStorage.getItem('refresh_token')) {
            logout();
            return;
          }
          await refreshToken();
          if (revision.current !== request) return;
          token = localStorage.getItem('access_token');
          if (!token) return;
          profile = await apiGet<User>(API_ENDPOINTS.AUTH.ME, { cache: 'no-store' });
        }
        if (current()) publish(profile);
      } catch {
        if (current()) setSessionError('We could not verify your saved session. Reload to retry or sign in again.');
      } finally {
        if (revision.current === request) setLoading(false);
      }
    };
    const synchronize = (event: StorageEvent) => {
      if (event.key === 'access_token' || event.key === null) void restore();
    };
    window.addEventListener('storage', synchronize);
    void restore();
    return () => {
      revision.current++;
      window.removeEventListener('storage', synchronize);
    };
  }, [logout, publish, refreshToken]);

  const login = async (email: string, password: string) => {
    const request = ++revision.current;
    try {
      const response = await apiPost<{ access_token: string; refresh_token: string }>(
        API_ENDPOINTS.AUTH.LOGIN, { email, password }
      );
      // Validate the new identity before replacing an existing local session.
      const profile = await apiGet<User>(API_ENDPOINTS.AUTH.ME, {
        headers: { Authorization: `Bearer ${response.access_token}` },
        cache: 'no-store',
      });
      if (request !== revision.current) throw new Error('The active session changed. Sign in again.');
      localStorage.setItem('refresh_token', response.refresh_token);
      setAuthToken(response.access_token);
      publish(profile);
    } finally {
      if (request === revision.current) setLoading(false);
    }
  };

  const signup = async (email: string, password: string, fullName: string) => {
    const request = revision.current;
    await apiPost<User>(API_ENDPOINTS.AUTH.SIGNUP, { email, password, full_name: fullName });
    if (request !== revision.current) throw new Error('The active session changed. Sign in again.');
    await login(email, password);
  };

  const value: AuthContextType = {
    user,
    loading,
    sessionError,
    isAuthenticated: !!user,
    isLoading: loading,
    login,
    logout,
    signup,
    refreshToken,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
