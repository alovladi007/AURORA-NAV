/**
 * Axios-style API wrappers for pages using the { data } response convention.
 * Thin adapters over the shared fetch client in api-config.ts.
 */
import { apiGet, apiPost, apiPatch, apiDelete } from './api-config';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

async function wrap<T>(promise: Promise<T>): Promise<{ data: T }> {
  return { data: await promise };
}

export const organizationsApi = {
  list: () => wrap(apiGet(`${API_BASE}/api/v1/organizations`)),
  get: (orgId: number | string) => wrap(apiGet(`${API_BASE}/api/v1/organizations/${orgId}`)),
  create: (payload: any) => wrap(apiPost(`${API_BASE}/api/v1/organizations`, payload)),
  update: (orgId: number | string, payload: any) =>
    wrap(apiPatch(`${API_BASE}/api/v1/organizations/${orgId}`, payload)),
  remove: (orgId: number | string) => wrap(apiDelete(`${API_BASE}/api/v1/organizations/${orgId}`)),
};

export const projectsApi = {
  list: (orgId: number | string) =>
    wrap(apiGet(`${API_BASE}/api/v1/organizations/${orgId}/projects`)),
  get: (orgId: number | string, projectId: number | string) =>
    wrap(apiGet(`${API_BASE}/api/v1/organizations/${orgId}/projects/${projectId}`)),
  create: (orgId: number | string, payload: any) =>
    wrap(apiPost(`${API_BASE}/api/v1/organizations/${orgId}/projects`, payload)),
};
