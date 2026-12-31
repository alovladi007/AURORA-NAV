/**
 * API Configuration and Client
 * Centralized configuration for all backend API endpoints
 */

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * API Endpoints Configuration
 */
export const API_ENDPOINTS = {
  // Auth endpoints
  AUTH: {
    LOGIN: `${API_BASE_URL}/api/v1/auth/login`,
    SIGNUP: `${API_BASE_URL}/api/v1/auth/signup`,
    LOGOUT: `${API_BASE_URL}/api/v1/auth/logout`,
    REFRESH: `${API_BASE_URL}/api/v1/auth/refresh`,
    ME: `${API_BASE_URL}/api/v1/auth/me`,
  },

  // Organization endpoints
  ORGANIZATIONS: {
    LIST: `${API_BASE_URL}/api/v1/organizations`,
    CREATE: `${API_BASE_URL}/api/v1/organizations`,
    GET: (id: string | number) => `${API_BASE_URL}/api/v1/organizations/${id}`,
    UPDATE: (id: string | number) => `${API_BASE_URL}/api/v1/organizations/${id}`,
    DELETE: (id: string | number) => `${API_BASE_URL}/api/v1/organizations/${id}`,
  },

  // Project endpoints
  PROJECTS: {
    LIST: (orgId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects`,
    CREATE: (orgId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects`,
    GET: (orgId: string | number, projectId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}`,
    UPDATE: (orgId: string | number, projectId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}`,
    DELETE: (orgId: string | number, projectId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}`,
  },

  // Mission endpoints
  MISSIONS: {
    LIST: (orgId: string | number, projectId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}/missions`,
    CREATE: (orgId: string | number, projectId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}/missions`,
    GET: (orgId: string | number, projectId: string | number, missionId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}`,
    UPDATE: (orgId: string | number, projectId: string | number, missionId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}`,
    DELETE: (orgId: string | number, projectId: string | number, missionId: string | number) => `${API_BASE_URL}/api/v1/organizations/${orgId}/projects/${projectId}/missions/${missionId}`,
  },
};

/**
 * Simulation API Endpoints
 */
export const SIMULATION_API = {
  // Navigation simulations
  INS_DRIFT: `${API_BASE_URL}/api/v1/simulations/run/ins-drift`,
  DVL_AIDING: `${API_BASE_URL}/api/v1/simulations/run/dvl-aiding`,
  LBL_POSITIONING: `${API_BASE_URL}/api/v1/simulations/run/lbl-positioning`,
  EKF_FUSION: `${API_BASE_URL}/api/v1/simulations/run/full-fusion`, // Backend route is 'full-fusion' not 'ekf-fusion'
  TAN_CORRELATION: `${API_BASE_URL}/api/v1/simulations/run/tan`, // TODO: Backend route needs to be added
  USBL_POSITIONING: `${API_BASE_URL}/api/v1/simulations/run/usbl`, // TODO: Backend route needs to be added
  MONTE_CARLO: `${API_BASE_URL}/api/v1/simulations/run/monte-carlo`,
  ALLAN_VARIANCE: `${API_BASE_URL}/api/v1/simulations/analyze/allan-variance`, // Backend route is under /analyze not /run
  IMU_CHARACTERIZATION: `${API_BASE_URL}/api/v1/simulations/run/imu-characterization`, // TODO: Backend route needs to be added

  // Communications simulations
  MODULATION: `${API_BASE_URL}/api/v1/communications/modulation/simulate`, // Backend has /simulate suffix
  OFDM: `${API_BASE_URL}/api/v1/communications/ofdm/simulate`, // Backend has /simulate suffix
  MAC: `${API_BASE_URL}/api/v1/communications/mac/simulate`, // Backend has /simulate suffix
  LINK_BUDGET: (domain: string = 'acoustic') => `${API_BASE_URL}/api/v1/communications/link-budget/${domain}`,
  CHANNEL: `${API_BASE_URL}/api/v1/communications/channel/underwater/characteristics`, // Full backend path
  FEC: `${API_BASE_URL}/api/v1/communications/coding/compare-ber`, // Backend route is /coding/compare-ber
  SPECTRUM: `${API_BASE_URL}/api/v1/communications/spectrum/sense`, // Backend route is /spectrum/sense
  RELAY: `${API_BASE_URL}/api/v1/communications/relay-buoy/simulate`, // Backend has /simulate suffix
  LPI: `${API_BASE_URL}/api/v1/communications/lpi-waveforms`, // TODO: Backend route needs to be added
  DOPPLER: `${API_BASE_URL}/api/v1/communications/doppler`,
  ROUTING: `${API_BASE_URL}/api/v1/communications/routing`, // TODO: Backend route needs to be added

  // Alias keys kept for older demo pages (same endpoints as above)
  CODING_COMPARE: `${API_BASE_URL}/api/v1/communications/coding/compare-ber`,
  MAC_COMPARE: `${API_BASE_URL}/api/v1/communications/mac/compare`,
  OFDM_SIMULATE: `${API_BASE_URL}/api/v1/communications/ofdm/simulate`,
  RELAY_BUOY: `${API_BASE_URL}/api/v1/communications/relay-buoy/simulate`,
  SPECTRUM_SENSE: `${API_BASE_URL}/api/v1/communications/spectrum/sense`,

  // ML simulations
  ML_CHANNEL_PREDICTION: `${API_BASE_URL}/api/v1/ml/channel/predict`,
  ML_INS_CORRECTION: `${API_BASE_URL}/api/v1/ml/ins/correct`,
  ML_ANOMALY_DETECTION: `${API_BASE_URL}/api/v1/ml/anomaly/detect`,
  ML_CHANNEL_PREDICT: `${API_BASE_URL}/api/v1/ml/channel/predict`,
  ML_INS_CORRECT: `${API_BASE_URL}/api/v1/ml/ins/correct`,
  ML_ANOMALY_DETECT: `${API_BASE_URL}/api/v1/ml/anomaly/detect`,
};

/**
 * API Error Class
 */
export class APIError extends Error {
  constructor(
    public status: number,
    public statusText: string,
    public data?: any
  ) {
    super(`API Error ${status}: ${statusText}`);
    this.name = 'APIError';
  }
}

/**
 * Get authentication token from storage
 */
function getAuthToken(): string | null {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem('access_token');
}

/**
 * Resolve a possibly-relative API path against the configured backend.
 * Pages may call apiGet('/api/v1/...'); the browser must hit the backend
 * origin, never the frontend's own port.
 */
function resolveUrl(url: string): string {
  return url.startsWith('/') ? `${API_BASE_URL}${url}` : url;
}

/**
 * Public accessor for the current auth token (e.g. for WebSocket auth).
 */
export function getAuthTokenValue(): string | null {
  return getAuthToken();
}

/**
 * Set authentication token in storage
 */
export function setAuthToken(token: string): void {
  if (typeof window === 'undefined') return;
  localStorage.setItem('access_token', token);
}

/**
 * Clear authentication token
 */
export function clearAuthToken(): void {
  if (typeof window === 'undefined') return;
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
}

/**
 * Generic API POST request
 */
export async function apiPost<T = any>(
  url: string,
  data: any,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();

  try {
    const response = await fetch(resolveUrl(url), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        ...options.headers,
      },
      body: JSON.stringify(data),
      ...options,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new APIError(response.status, response.statusText, errorData);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }
    throw new Error(`Network error: ${error instanceof Error ? error.message : 'Unknown error'}`);
  }
}

/**
 * Generic API GET request
 */
export async function apiGet<T = any>(
  url: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();

  try {
    const response = await fetch(resolveUrl(url), {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        ...options.headers,
      },
      ...options,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new APIError(response.status, response.statusText, errorData);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }
    throw new Error(`Network error: ${error instanceof Error ? error.message : 'Unknown error'}`);
  }
}

/**
 * Generic API PUT request
 */
export async function apiPut<T = any>(
  url: string,
  data: any,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();

  try {
    const response = await fetch(resolveUrl(url), {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        ...options.headers,
      },
      body: JSON.stringify(data),
      ...options,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new APIError(response.status, response.statusText, errorData);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }
    throw new Error(`Network error: ${error instanceof Error ? error.message : 'Unknown error'}`);
  }
}

/**
 * Generic API PATCH request
 */
export async function apiPatch<T = any>(
  url: string,
  data: any,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();

  try {
    const response = await fetch(resolveUrl(url), {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        ...options.headers,
      },
      body: JSON.stringify(data),
      ...options,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new APIError(response.status, response.statusText, errorData);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }
    throw new Error(`Network error: ${error instanceof Error ? error.message : 'Unknown error'}`);
  }
}

/**
 * Generic API DELETE request
 */
export async function apiDelete<T = any>(
  url: string,
  options: RequestInit = {}
): Promise<T | void> {
  const token = getAuthToken();

  try {
    const response = await fetch(resolveUrl(url), {
      method: 'DELETE',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        ...options.headers,
      },
      ...options,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new APIError(response.status, response.statusText, errorData);
    }

    // DELETE may return 204 No Content
    if (response.status === 204) {
      return;
    }

    return await response.json();
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }
    throw new Error(`Network error: ${error instanceof Error ? error.message : 'Unknown error'}`);
  }
}

/**
 * Helper function to handle API errors gracefully
 */
export function handleAPIError(error: unknown): string {
  if (error instanceof APIError) {
    if (error.data?.detail) {
      return typeof error.data.detail === 'string'
        ? error.data.detail
        : JSON.stringify(error.data.detail);
    }
    return `${error.status}: ${error.statusText}`;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return 'An unknown error occurred';
}

export default {
  API_ENDPOINTS,
  SIMULATION_API,
  apiPost,
  apiGet,
  apiPut,
  apiPatch,
  apiDelete,
  setAuthToken,
  clearAuthToken,
  getAuthTokenValue,
  handleAPIError,
};
