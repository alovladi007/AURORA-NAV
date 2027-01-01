import { useQuery } from '@tanstack/react-query';
import { apiGet } from '@/lib/api-config';

export type Location = { lat: number; lon: number };
export type Site = Location & { name: string };
export type Tab =
  | 'Ocean atlas'
  | 'Hydrography'
  | 'Buoy lab'
  | 'Storm archive'
  | 'Atmosphere'
  | 'Ocean AI'
  | 'Notebook';
export type Layer = 'mean' | 'sd' | 'negative';
export type Relief = {
  cells: number;
  negative_cells: number;
  doi: string;
  url: string;
  palettes: Record<Layer, [number, string][]>;
  tiles: { tile: string; file: string; cells: number; sha256: string }[];
};
export type Cell = Location & {
  mean_m: number;
  sd_m: number;
  low_m: number;
  high_m: number;
  samples: number;
  negative_pct: number;
};
export type Section = {
  length_km: number;
  points: (Location & {
    km: number;
    mean_m: number | null;
    low_m: number | null;
    high_m: number | null;
  })[];
};
export type Atlas = {
  title: string;
  period: string;
  source_url: string;
  profiles: number;
  paired_levels: number;
  months: number[];
  sites: Site[];
  periods: Record<string, number[]>;
};
export type Values = {
  temperature_c: number;
  salinity: number;
  sound_speed_m_s: number | null;
  temperature_count: number | null;
  salinity_count: number | null;
};
export type Level = Values & { depth_m: number };
export type Profile = Location & {
  period: string;
  month: number;
  distance_km: number;
  levels: Level[];
  warnings: string[];
  source_url: string;
  sha256: string;
  summary: {
    max_depth_m: number;
    min_sound_speed_m_s: number | null;
    min_sound_speed_depth_m: number | null;
    thermocline_depth_m: number | null;
  };
};
export type Cycle = { months: (Values & { month: number })[] };
export type Grid = { points: (Location & Values)[] };
export type Station = Site & {
  id: string;
  station_url: string;
  years: number[];
  wave_months: Record<string, number[]>;
  hourly_rows: number;
  raw_rows: number;
  provider: string;
};
export type Catalog = {
  station_years: number;
  raw_rows: number;
  hourly_rows: number;
  test_year: number;
  train_through: number;
  calibration_year: number;
  horizons: number[];
  stations: Station[];
  source_url: string;
  model: string;
};
export type Sample = {
  time: string;
  wave_m: number | null;
  wind_ms: number | null;
  sst_c: number | null;
  period_s: number | null;
  pressure_hpa: number | null;
  predicted_m: number | null;
  persistence_m: number | null;
  lower_m: number | null;
  upper_m: number | null;
};
export type Summary = {
  year: number;
  hours: number;
  wave_hours: number;
  mean_wave_m: number | null;
  max_wave_m: number | null;
  mean_wind_ms: number | null;
  mean_sst_c: number | null;
  mean_period_s: number | null;
  mean_energy_j_m2: number | null;
};
export type Score = {
  n: number;
  mae_m: number;
  rmse_m: number;
  persistence_mae_m: number;
  skill_pct: number | null;
  coverage_pct: number | null;
  gain_interval_m: number[] | null;
  at_least_3m: { n: number; mae_m: number | null; persistence_mae_m: number | null };
};
export type Observations = {
  station: Station;
  source_url: string;
  source_sha256: string;
  source_lat: number;
  source_lon: number;
  year: number;
  month: number;
  summary: Summary;
  series: Sample[];
  history: Summary[];
  metrics: Score | null;
};
export type Storm = {
  id: string;
  name: string;
  year: number;
  first: string;
  last: string;
  fixes: number;
  max_wind_kt: number | null;
  min_pressure_hpa: number | null;
  landfalls: number;
  distance_km: number | null;
};
export type StormIndex = {
  source_url: string;
  storms: number;
  fixes: number;
  total: number;
  results: Storm[];
};
export type Fix = Location & {
  time: string;
  wind_kt: number | null;
  pressure_hpa: number | null;
  event: string;
  status: string;
  distance_km: number;
};
export type Track = Storm & { track: Fix[]; nearest_index: number; source_url: string };
export const MONTHS = [
  'Annual',
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];
export const DEFAULT: Location = { lat: 18.5, lon: -74.5 };
export const BASE = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000') + '/api/v1/';
export const queryPoint = ({ lat, lon }: Location) => 'lat=' + lat + '&lon=' + lon;
export const position = ({ lat, lon }: Location) =>
  Math.abs(lat).toFixed(2) +
  '°' +
  (lat < 0 ? 'S' : 'N') +
  '  ' +
  Math.abs(lon).toFixed(2) +
  '°' +
  (lon < 0 ? 'W' : 'E');
export const count = (n: number) => n.toLocaleString('en-US');
export const show = (v: number | null | undefined, digits = 1, unit = '') =>
  v == null || !Number.isFinite(v) ? '—' : v.toFixed(digits) + unit;
export function useOcean<T>(key: string | null) {
  return useQuery<T>({
    queryKey: ['geoantilles', key],
    enabled: !!key,
    queryFn: ({ signal }) => apiGet<T>('/api/v1/' + key, { signal }),
    staleTime: 15 * 60_000,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
