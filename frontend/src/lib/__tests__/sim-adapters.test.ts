import {
  adaptDvlAiding, adaptFullFusion, adaptInsDrift, adaptLblPositioning, adaptMonteCarlo, adaptTan,
} from '../sim-adapters';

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

it('keeps valid LBL fixes aligned with reference positions and north-major GDOP rows', () => {
  const result = adaptLblPositioning({
    true_trajectory: trajectory,
    lbl_positions: [[3, 4, -50], null, [4, 1, -50]],
    valid_flags: [true, false, true],
    gdops: [2, null, 4],
    transponder_positions: [[10, 20, -80]],
    gdop_grid: [[1, 2, 3], [4, 5, 6]],
    gdop_x: [0, 10],
    gdop_y: [0, 20, 40],
    cep_m: 3,
  });
  expect(result.estimated_positions).toEqual([[4, 3], [1, 4]]);
  expect(result.position_errors).toEqual([5, 1]);
  expect(result.average_gdop).toBe(3);
  expect(result.gdop_x).toEqual([0, 20, 40]);
  expect(result.gdop_y).toEqual([0, 10]);
  expect(result.transponder_positions[0]).toEqual([20, 10]);
});

it('interprets the EKF uncertainty as the square root of horizontal covariance trace', () => {
  const result = adaptFullFusion({
    true_trajectory: trajectory,
    ekf_trajectory: trajectory,
    errors: {
      position_uncertainty_1sigma_m: [0, 2, 3],
      ins_horizontal_error_m: [0, 5, 12],
      ekf_horizontal_error_m: [0, 0, 3],
      ekf_final_error_m: 3,
      ekf_rms_error_m: Math.sqrt(3),
    },
    measurement_counts: { dvl_updates: 0, lbl_updates: 1, pressure_updates: 1 },
  });
  expect(result.covariance_trace).toEqual([0, 4, 9]);
  expect(result.ins_error_m).toEqual([0, 5, 12]);
  expect(result.measurement_counts.dvl_updates).toBe(0);
  expect(result).not.toHaveProperty('innovations');
});

it('matches the TAN surface and path orientations and rejects a changed sample window', () => {
  const north = Array.from({ length: 20 }, (_, i) => i * 10);
  const east = north.map(x => x + 1);
  const response = {
    terrain: { x: [0, 100], y: [0, 20, 40], z: [[-80, -79, -83], [-82, -78, -85]] },
    trajectory: { x: north, y: east, z: north.map(() => -50) },
    ins_estimate: { x: north, y: east },
    tan_estimate: { x: north, y: east },
    errors: { ins: north, tan: east },
    metrics: { ins_final_error_m: 190, tan_final_error_m: 191, tan_rms_error_m: 112, num_tercom_fixes: 0 },
  };
  const result = adaptTan(response, 200);
  expect(result.terrain.x).toEqual([0, 20, 40]);
  expect(result.trajectory.x).toEqual(east);
  expect(result.time_s[19]).toBe(190);
  expect(result.acceptedFixes).toBe(0);
  expect(() => adaptTan(response, 210)).toThrow(/mismatched duration/);
});
