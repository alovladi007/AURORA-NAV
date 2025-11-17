/**
 * TypeScript types matching the backend API schemas.
 */

// Enums
export enum BillingTier {
  FREE = 'free',
  PROFESSIONAL = 'professional',
  ENTERPRISE = 'enterprise',
}

export enum MemberRole {
  ADMIN = 'admin',
  ENGINEER = 'engineer',
  VIEWER = 'viewer',
}

export enum SimulationStatus {
  PENDING = 'pending',
  RUNNING = 'running',
  COMPLETED = 'completed',
  FAILED = 'failed',
  CANCELLED = 'cancelled',
}

export enum SimulationType {
  SINGLE = 'single',
  MONTE_CARLO = 'monte_carlo',
}

// User types
export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superadmin: boolean;
  created_at: string;
}

export interface UserSignup {
  email: string;
  full_name: string;
  password: string;
}

export interface UserLogin {
  email: string;
  password: string;
}

export interface Token {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

// Organization types
export interface Organization {
  id: number;
  name: string;
  slug: string;
  billing_tier: BillingTier;
  created_at: string;
  updated_at: string;
}

export interface OrganizationWithStats extends Organization {
  project_count: number;
  member_count: number;
}

export interface OrganizationCreate {
  name: string;
  slug: string;
  billing_tier?: BillingTier;
}

// Membership types
export interface Membership {
  id: number;
  user_id: number;
  organization_id: number;
  role: MemberRole;
  created_at: string;
}

export interface MembershipWithUser extends Membership {
  user: User;
}

// Project types
export interface Project {
  id: number;
  organization_id: number;
  name: string;
  description: string | null;
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectWithStats extends Project {
  mission_count: number;
  simulation_count: number;
}

export interface ProjectCreate {
  name: string;
  description?: string;
}

// Mission types
export interface Mission {
  id: number;
  project_id: number;
  name: string;
  description: string | null;
  vehicle_model: string;
  environment_config: Record<string, any> | null;
  sensor_config: Record<string, any> | null;
  waypoints: Array<Record<string, any>> | null;
  mission_duration_estimate_s: number | null;
  created_at: string;
  updated_at: string;
}

export interface MissionWithStats extends Mission {
  simulation_run_count: number;
  latest_run_status: string | null;
}

export interface MissionCreate {
  name: string;
  description?: string;
  vehicle_model?: string;
  environment_config?: Record<string, any>;
  sensor_config?: Record<string, any>;
  waypoints?: Array<Record<string, any>>;
  mission_duration_estimate_s?: number;
}

// Simulation Run types
export interface SimulationRun {
  id: number;
  mission_id: number;
  simulation_type: SimulationType;
  status: SimulationStatus;
  started_at: string | null;
  completed_at: string | null;
  parameters: Record<string, any> | null;
  results_location: string | null;
  summary_metrics: Record<string, any> | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface SimulationRunCreate {
  simulation_type?: SimulationType;
  parameters?: Record<string, any>;
}

// Common types
export interface MessageResponse {
  message: string;
  detail?: any;
}

export interface ErrorResponse {
  error: string;
  detail?: string;
  code?: string;
}
