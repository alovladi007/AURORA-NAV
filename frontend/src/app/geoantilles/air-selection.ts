/** The archive date is independent of the selected buoy month. */
export type AirSelection = { year: number; month: number; field: 'slp' | 'air'; site: number };
export const defaultAir: AirSelection = { year: 2024, month: 7, field: 'slp', site: 1 };

export function readAir(query: URLSearchParams): AirSelection {
  const integer = (key: string, min: number, max: number, fallback: number) => {
    const raw = query.get(key) || '';
    if (!/^\d+$/.test(raw)) return fallback;
    const n = Number(raw);
    return n >= min && n <= max ? n : fallback;
  };
  return {
    year: integer('air_year', 1948, 2025, defaultAir.year),
    month: integer('air_month', 1, 12, defaultAir.month),
    field: query.get('air_field') === 'air' ? 'air' : 'slp',
    site: integer('air_site', 0, 5, defaultAir.site),
  };
}

export function writeAir(query: URLSearchParams, choice: AirSelection) {
  query.set('air_year', String(choice.year));
  query.set('air_month', String(choice.month));
  query.set('air_field', choice.field);
  query.set('air_site', String(choice.site));
}
