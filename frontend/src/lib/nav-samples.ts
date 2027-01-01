/** Data contracts for the seeded navigation sensor demonstrations. */
export const axes = ['x', 'y', 'z'] as const;
type Axis = typeof axes[number];
type Series = Record<Axis, number[]>;

function samples(values: unknown, size: number): values is number[] {
  return Array.isArray(values) && size > 0 && values.length === size && values.every(Number.isFinite);
}

function nonnegative(value: number) {
  return Number.isFinite(value) && value >= 0;
}

type Usbl = {
  simulation_type: 'usbl_positioning';
  num_fixes: number;
  transceiver: number[];
  true_position: Series;
  measured_position: Series;
  errors: number[];
  ranges: { true: number[]; measured: number[] };
  angles: {
    azimuthTrue: number[];
    azimuthMeasured: number[];
    elevationTrue: number[];
    elevationMeasured: number[];
  };
  metrics: {
    avg_error_m: number;
    rms_error_m: number;
    max_error_m: number;
    error_percent_of_range: number;
  };
};

export function adaptUsbl(raw: unknown, expected: number) {
  const data = raw as Usbl;
  const metrics = data?.metrics;
  if (
    data?.simulation_type !== 'usbl_positioning' ||
    data.num_fixes !== expected ||
    !samples(data.transceiver, 3) ||
    !axes.every(axis => samples(data.true_position?.[axis], expected)
      && samples(data.measured_position?.[axis], expected)) ||
    !samples(data.errors, expected) || !data.errors.every(nonnegative) ||
    ![data.ranges?.true, data.ranges?.measured, data.angles?.azimuthTrue,
      data.angles?.azimuthMeasured, data.angles?.elevationTrue, data.angles?.elevationMeasured]
      .every(series => samples(series, expected)) ||
    ![metrics?.avg_error_m, metrics?.rms_error_m, metrics?.max_error_m,
      metrics?.error_percent_of_range].every(nonnegative)
  ) {
    throw new Error('The USBL simulation returned incomplete fixes or error metrics.');
  }
  return data;
}

type Deviation = Record<Axis, { tau: number[]; adev: number[] }>;
type Characterization = { gyro: Deviation; accel: Deviation; rate_hz: number };
type Imu = {
  simulation_type: 'imu_characterization';
  duration_s: number;
  sample_rate_hz: number;
  time_s: number[];
  gyro: Series;
  accel: Series;
  statistics: {
    num_samples: number;
    gyro_noise_std_configured: number;
    accel_noise_std_configured: number;
    gyro_noise_std_measured: number[];
    accel_noise_std_measured: number[];
  };
  characterization: Characterization | null;
};

export type ImuRequest = {
  duration: number;
  sample_rate: number;
  accel_noise: number;
  gyro_noise: number;
};

function increasing(data: number[]) {
  return data.every((value, index) => index === 0 || value > data[index - 1]);
}

function validDeviation(record: Deviation) {
  return axes.every(axis => {
    const values = record?.[axis];
    const size = values?.tau?.length;
    return samples(values?.tau, size) && increasing(values.tau) && values.tau[0] > 0
      && samples(values.adev, size) && values.adev.every(nonnegative);
  });
}

/** The backend sends subsampled readings, full-record statistics and optional Allan curves. */
export function adaptImu(raw: unknown, request: ImuRequest): Imu {
  const data = raw as Imu;
  const count = data?.time_s?.length;
  const stats = data?.statistics;
  if (
    data?.simulation_type !== 'imu_characterization' ||
    data.duration_s !== request.duration || data.sample_rate_hz !== request.sample_rate ||
    stats?.num_samples !== request.duration * request.sample_rate ||
    stats.gyro_noise_std_configured !== request.gyro_noise ||
    stats.accel_noise_std_configured !== request.accel_noise ||
    !samples(data.time_s, count) || count < 2 || count > stats.num_samples ||
    data.time_s[0] !== 0 || data.time_s[count - 1] >= request.duration || !increasing(data.time_s) ||
    !axes.every(axis => samples(data.gyro?.[axis], count) && samples(data.accel?.[axis], count)) ||
    ![stats.gyro_noise_std_measured, stats.accel_noise_std_measured]
      .every(series => samples(series, 3) && series.every(nonnegative))
  ) {
    throw new Error('The IMU response is incomplete or differs from the requested sample settings.');
  }
  const analysis = data.characterization;
  // The endpoint can return a characterization error alongside valid readings.
  const available = analysis?.rate_hz === request.sample_rate
    && validDeviation(analysis.gyro) && validDeviation(analysis.accel);
  return { ...data, characterization: available ? analysis : null };
}
