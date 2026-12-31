import { adaptDvlAiding, adaptInsDrift, adaptMonteCarlo } from '../sim-adapters';

const trajectory = [0, 1, 2].map(time => ({
  time,
  position: [2 * time, 0, -50],
  velocity: [2, 0, 0],
}));

it('counts integration intervals separately from the initial INS state', () => {
  const vectors = [[0, 0, 0], [1, 2, 0], [3, 4, 0]];
  const result = adaptInsDrift({
    true_trajectory: trajectory,
    errors: {
      position_errors: vectors,
      velocity_errors: vectors,
      attitude_errors: vectors,
      final_horizontal_error_m: 5,
      final_attitude_error_deg: [1, 2, -3],
    },
  });
  expect(result.num_steps).toBe(2);
  expect(result.duration_s).toBe(2);
  expect(result.time_s).toEqual([0, 1, 2]);
  expect(result.final_velocity_error_ms).toBe(5);
  expect(result.final_attitude_error_deg).toBe(3);
});

it('charts measured DVL speeds and preserves gaps when bottom lock is lost', () => {
  const result = adaptDvlAiding({
    true_trajectory: trajectory,
    ins_trajectory: trajectory,
    aided_trajectory: trajectory,
    dvl_velocities: [null, [3, 4, 12], null],
    dvl_config: { altitude_m: 50 },
    measurement_counts: { dvl_attempts: 2, dvl_updates: 1 },
    improvement: { improvement_factor: null, ins_only_final_error_m: 0, dvl_aided_final_error_m: 0 },
  });
  expect(result.dvl_speed_m_s).toEqual([null, 13, null]);
  expect(result.improvement_factor).toBeNull();
  expect(result.dvl_aided_trajectory[2]).toEqual([0, 4]);
});

it('plots real Monte Carlo samples separately from all final horizontal errors', () => {
  const sample = { x: [0, 4], y: [0, 3] };
  const result = adaptMonteCarlo({
    results: { final_errors: [[3, 4, 12], [0, 7, 9]], drift_percentages: [1, 2] },
    report: {
      detailed_statistics: {
        final_error_mean_m: 6,
        final_error_std_m: 1,
        cep_50_m: 6,
        r95_m: 6.9,
        drift_mean_percent: 1.5,
      },
    },
    sample_trajectories: [sample],
  });
  expect(result.runs).toHaveLength(2);
  expect(result.runs[0]).toMatchObject({ finalX: 4, finalY: 3 });
  expect(result.finalErrors).toEqual([5, 7]);
  expect(result.samples).toEqual([sample]);
  expect(result.stats.cep95).toBe(6.9);
});

it('rejects incomplete results before displaying a misleading zero-error summary', () => {
  expect(() => adaptInsDrift({ true_trajectory: trajectory })).toThrow(/incomplete/);
  expect(() => adaptMonteCarlo({ results: {} })).toThrow(/incomplete/);
  expect(() => adaptDvlAiding({ aided_trajectory: trajectory })).toThrow(/incomplete/);
});
