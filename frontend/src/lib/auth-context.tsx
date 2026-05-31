'use client';

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { apiPost, apiGet, setAuthToken, clearAuthToken, API_ENDPOINTS } from './api-config';

interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

interface AuthContextType {
  user: User | null;
  loading: boolean;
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

  // Check if auth is enabled via env var
  const authEnabled = process.env.NEXT_PUBLIC_ENABLE_AUTH === 'true';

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
        setUser(userData);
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
      setUser(userData);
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
