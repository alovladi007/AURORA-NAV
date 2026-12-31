import { defaultAir, readAir, writeAir, type AirSelection } from '../air-selection';

test('the regional air study and buoy selection round-trip independently', () => {
  const query = new URLSearchParams('view=air&year=2016&month=10&station=42058');
  const air: AirSelection = { year: 1948, month: 2, field: 'air', site: 0 };
  writeAir(query, air);
  expect(readAir(new URLSearchParams(query.toString()))).toEqual(air);
  expect(query.get('year')).toBe('2016');
  expect(query.get('month')).toBe('10');
});

test('legacy or malformed links yield valid archive controls', () => {
  expect(readAir(new URLSearchParams('view=library&year=2023&month=5'))).toEqual(defaultAir);
  for (const raw of ['2026', '-1', '1.5', 'foo', '1e2', '']) {
    const query = new URLSearchParams({ air_year: raw, air_month: raw, air_field: raw, air_site: raw });
    expect(readAir(query)).toEqual(defaultAir);
  }
});
