'use client';

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { apiPost, apiGet, setAuthToken, clearAuthToken, API_ENDPOINTS } from './api-config';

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

  // Auth is enabled unless explicitly disabled. The old opt-IN gate
  // (=== 'true') meant the stored token was never loaded on page refresh
  // when the env var was unset — the UI looked logged-out (nav showed
  // "Sign In") even though the session token was valid.
  const authEnabled = process.env.NEXT_PUBLIC_ENABLE_AUTH !== 'false';

  // Load user on mount
  useEffect(() => {
    if (!authEnabled) {
      setLoading(false);
      return;
    }

    const loadUser = async () => {
      const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null;

      if (!token) {
        setLoading(false);
        return;
      }

      try {
        const userData = await apiGet<User>(API_ENDPOINTS.AUTH.ME);
        setUser(enrichUser(userData));
      } catch (error) {
        console.error('Failed to load user:', error);
        clearAuthToken();
      } finally {
        setLoading(false);
      }
    };

    loadUser();
  }, [authEnabled]);

  const login = async (email: string, password: string) => {
    try {
      // Login returns only tokens, not user
      const response = await apiPost<{ access_token: string; refresh_token: string }>(
        API_ENDPOINTS.AUTH.LOGIN,
        { email, password }
      );

      setAuthToken(response.access_token);
      if (typeof window !== 'undefined') {
        localStorage.setItem('refresh_token', response.refresh_token);
      }

      // Fetch user details after setting token
      const userData = await apiGet<User>(API_ENDPOINTS.AUTH.ME);
      setUser(enrichUser(userData));
    } catch (error) {
      console.error('Login failed:', error);
      throw error;
    }
  };

  const signup = async (email: string, password: string, fullName: string) => {
    try {
      // Signup returns only user, not tokens
      await apiPost<User>(
        API_ENDPOINTS.AUTH.SIGNUP,
        { email, password, full_name: fullName }
      );

      // Login after successful signup to get tokens and set user
      await login(email, password);
    } catch (error) {
      console.error('Signup failed:', error);
      throw error;
    }
  };

  const logout = () => {
    clearAuthToken();
    setUser(null);
  };

  const refreshToken = async () => {
    try {
      const refresh = typeof window !== 'undefined' ? localStorage.getItem('refresh_token') : null;
      if (!refresh) {
        throw new Error('No refresh token available');
      }

      const response = await apiPost<{ access_token: string }>(
        API_ENDPOINTS.AUTH.REFRESH,
        { refresh_token: refresh }
      );

      setAuthToken(response.access_token);
    } catch (error) {
      console.error('Token refresh failed:', error);
      logout();
      throw error;
    }
  };

  const value: AuthContextType = {
    user,
    loading,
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
