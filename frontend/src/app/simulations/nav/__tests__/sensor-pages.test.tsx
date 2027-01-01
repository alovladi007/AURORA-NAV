import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import Plot from '@/components/PlotlyChart';
import { apiPost, SIMULATION_API } from '@/lib/api-config';
import { adaptImu, adaptUsbl } from '@/lib/nav-samples';
import IMUPage from '../imu/page';
import USBLPage from '../usbl/page';

jest.mock('@/components/PlotlyChart', () => ({ __esModule: true, default: jest.fn(() => null) }));
jest.mock('@/lib/api-config', () => ({
  ...jest.requireActual('@/lib/api-config'),
  apiPost: jest.fn(),
}));

const post = jest.mocked(apiPost);
const plots = jest.mocked(Plot);
const series = (value: number) => Array.from({ length: 10 }, () => value);
const axes = (x: number, y: number, z: number) => ({ x: series(x), y: series(y), z: series(z) });
const fixes = {
  simulation_type: 'usbl_positioning',
  num_fixes: 10,
  transceiver: [0, 0, 0],
  true_position: axes(100, 0, -50),
  measured_position: axes(101, 0, -50),
  errors: series(1),
  ranges: { true: series(111.8), measured: series(112.7) },
  angles: {
    azimuthTrue: series(0), azimuthMeasured: series(0),
    elevationTrue: series(-26.6), elevationMeasured: series(-26.3),
  },
  metrics: { avg_error_m: 1, max_error_m: 1, rms_error_m: 1, error_percent_of_range: 0.894 },
};

const imuRequest = { duration: 10, sample_rate: 1, gyro_noise: 0.002, accel_noise: 0.01 };
const curves = {
  x: { tau: [1], adev: [0.001] },
  y: { tau: [1], adev: [0.002] },
  z: { tau: [1], adev: [0.003] },
};
const imu = {
  simulation_type: 'imu_characterization',
  duration_s: 10,
  sample_rate_hz: 1,
  time_s: Array.from({ length: 10 }, (_, i) => i),
  gyro: axes(0.01, -0.02, 0.03),
  accel: axes(0.01, 0.02, -9.8),
  statistics: {
    num_samples: 10, gyro_noise_std_configured: 0.002, accel_noise_std_configured: 0.01,
    gyro_noise_std_measured: [0.001, 0.002, 0.003],
    accel_noise_std_measured: [0.01, 0.02, 0.03],
  },
  characterization: { rate_hz: 1, gyro: curves, accel: curves },
};

beforeEach(() => { jest.clearAllMocks(); });

it('sends both USBL noise settings, plots elevation and drops stale fixes after edits', async () => {
  post.mockResolvedValueOnce(fixes);
  render(<USBLPage />);
  const count = screen.getByLabelText('Number of fixes');
  fireEvent.change(count, { target: { value: '10' } });
  fireEvent.change(screen.getByLabelText(/Angle noise/), { target: { value: '3.5' } });
  fireEvent.click(screen.getByRole('button', { name: 'Run USBL Simulation' }));
  expect(await screen.findByText('3D error across 10 fixes')).toBeInTheDocument();
  expect(post).toHaveBeenCalledWith(SIMULATION_API.USBL_POSITIONING, {
    num_fixes: 10, bearing_noise_deg: 3.5, range_noise: 0.5,
  });
  const elevation = plots.mock.calls.find(([props]) => props.layout.yaxis?.title === 'Elevation (°)');
  expect(elevation?.[0].data[1].y).toEqual(fixes.angles.elevationMeasured);
  fireEvent.change(count, { target: { value: '10.5' } });
  expect(screen.queryByText('3D error across 10 fixes')).not.toBeInTheDocument();
  expect(screen.getByRole('button')).toBeDisabled();
});

it('uses returned six-axis readings and preserves the gyro units and static reference', async () => {
  post.mockResolvedValueOnce(imu);
  render(<IMUPage />);
  fireEvent.change(screen.getByLabelText('Duration (s)'), { target: { value: '10' } });
  fireEvent.change(screen.getByLabelText('Sample rate (Hz)'), { target: { value: '1' } });
  fireEvent.change(screen.getByLabelText(/Gyroscope noise/), { target: { value: '0.002' } });
  fireEvent.click(screen.getByRole('button', { name: 'Run Characterization' }));
  expect(await screen.findByText('Standard deviation by axis')).toBeInTheDocument();
  expect(post).toHaveBeenCalledWith(SIMULATION_API.IMU_CHARACTERIZATION, imuRequest);
  const chart = (title: string) => plots.mock.calls.find(([p]) => p.layout.yaxis.title === title)?.[0];
  expect(chart('Angular rate (rad/s)').data[1]).toMatchObject({ x: imu.time_s, y: imu.gyro.y });
  expect(chart('Residual (m/s²)').data[2].y[0]).toBeCloseTo(0.01);
  expect(chart('Allan deviation (rad/s)').data[2].y).toEqual(curves.z.adev);
  fireEvent.click(screen.getByLabelText('Subtract the static accelerometer reference'));
  expect(chart('Specific force (m/s²)').data[2].y).toEqual(imu.accel.z);
  fireEvent.change(screen.getByLabelText('Sample rate (Hz)'), { target: { value: '1000' } });
  fireEvent.change(screen.getByLabelText('Duration (s)'), { target: { value: '201' } });
  expect(screen.getByRole('alert')).toHaveTextContent('200,000');
  expect(screen.getByRole('button')).toBeDisabled();
  expect(screen.queryByText('Standard deviation by axis')).not.toBeInTheDocument();
});

it('keeps valid IMU readings when the optional Allan analysis failed', () => {
  const partial = adaptImu({ ...imu, characterization: { error: 'Unavailable' } }, imuRequest);
  expect(partial.characterization).toBeNull();
  expect(partial.gyro).toEqual(imu.gyro);
});

it('rejects truncated sensor data instead of inventing zero measurements', () => {
  expect(() => adaptUsbl({ ...fixes, errors: [] }, 10)).toThrow(/incomplete/);
  expect(() => adaptUsbl({ ...fixes, metrics: null }, 10)).toThrow(/incomplete/);
  expect(() => adaptImu({ ...imu, time_s: [0, 1] }, imuRequest)).toThrow(/incomplete/);
  expect(() => adaptImu(imu, { ...imuRequest, duration: 30 })).toThrow(/incomplete/);
});
