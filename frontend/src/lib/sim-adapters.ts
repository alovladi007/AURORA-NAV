/**
 * Adapters mapping real backend simulation responses to the field names the
 * demo pages render. The pages were originally written against an earlier
 * response design; adapting in one place keeps every chart working against
 * the actual API.
 */

/** /simulations/run/ins-drift → INS page shape */
export function adaptInsDrift(resp: any) {
  const errors = resp?.errors ?? {};
  const traj: any[] = resp?.true_trajectory ?? [];
  const posErr: number[][] = errors.position_errors ?? [];
  const attErr: number[][] = errors.attitude_errors ?? [];
  const velErr: number[][] = errors.velocity_errors ?? [];
  if (!traj.length || ![posErr, attErr, velErr].every((rows) => rows.length === traj.length) ||
      !Number.isFinite(errors.final_horizontal_error_m) ||
      !Number.isFinite(errors.final_attitude_error_deg?.[2])) {
    throw new Error('The INS simulation returned incomplete error measurements.');
  }

  const lastVel = velErr[velErr.length - 1];
  const finalAtt: number[] = errors.final_attitude_error_deg;
  const duration = traj[traj.length - 1].time;
  const finalErr = errors.final_horizontal_error_m;

  return {
    ...resp,
    time_s: traj.map((s: any) => s.time),
    position_error_m: posErr,
    attitude_error_deg: attErr.map((a) => a.map((rad: number) => (rad * 180) / Math.PI)),
    final_position_error_m: finalErr,
    final_velocity_error_ms: Math.hypot(...lastVel),
    final_attitude_error_deg: Math.abs(finalAtt[2]),
    duration_s: duration,
    num_steps: Math.max(0, traj.length - 1),
    drift_percent: errors.drift_percent ?? 0,
    drift_rate_m_per_h: duration > 0 ? (finalErr / duration) * 3600 : null,
  };
}

/** /simulations/run/dvl-aiding → DVL page shape */
export function adaptDvlAiding(resp: any) {
  const impr = resp?.improvement ?? {};
  const trueTraj: any[] = resp?.true_trajectory ?? [];
  const insTraj: any[] = resp?.ins_trajectory ?? [];
  const aidedTraj: any[] = resp?.aided_trajectory ?? [];
  const measurements: (number[] | null)[] = resp?.dvl_velocities ?? [];
  if (!trueTraj.length || insTraj.length !== trueTraj.length || aidedTraj.length !== trueTraj.length ||
      measurements.length !== trueTraj.length || !resp?.measurement_counts || !resp?.dvl_config ||
      !Number.isFinite(impr.ins_only_final_error_m) || !Number.isFinite(impr.dvl_aided_final_error_m)) {
    throw new Error('The DVL simulation returned incomplete measurements or trajectories.');
  }

  const pair = (s: any) => [s.position?.[1] ?? 0, s.position?.[0] ?? 0]; // [east, north]
  const horizErr = (est: any[], i: number) => {
    const t = trueTraj[i];
    const e = est[i];
    if (!t || !e) return 0;
    return Math.hypot(
      (e.position?.[0] ?? 0) - (t.position?.[0] ?? 0),
      (e.position?.[1] ?? 0) - (t.position?.[1] ?? 0)
    );
  };

  const improvement = impr.improvement_factor;

  return {
    ...resp,
    time_s: insTraj.map((s: any) => s.time),
    ins_only_trajectory: insTraj.map(pair),
    dvl_aided_trajectory: aidedTraj.map(pair),
    ins_only_error_m: insTraj.map((_: any, i: number) => horizErr(insTraj, i)),
    dvl_aided_error_m: aidedTraj.map((_: any, i: number) => horizErr(aidedTraj, i)),
    // Only real bottom-lock measurements belong on this chart. The aided
    // estimate still has a velocity when the DVL drops out.
    dvl_speed_m_s: measurements.map((v) => v === null ? null : Math.hypot(...v)),
    ins_only_final_error_m: impr.ins_only_final_error_m,
    dvl_aided_final_error_m: impr.dvl_aided_final_error_m,
    improvement_factor: Number.isFinite(improvement) ? improvement : null,
  };
}

function numbers(values: unknown, size?: number): values is number[] {
  return Array.isArray(values) && values.length > 0 &&
    (size == null || size === values.length) && values.every(Number.isFinite);
}

function position(value: unknown): value is number[] {
  return numbers(value) && value.length >= 2;
}

// Plots use east on the horizontal axis. The server returns [north, east, z].
const eastNorth = (point: number[]) => [point[1], point[0]];

function grid(rows: unknown, north: unknown, east: unknown) {
  return numbers(north) && numbers(east) && Array.isArray(rows)
    && rows.length === north.length && rows.every(row => numbers(row, east.length));
}

/** Fixed square-array /simulations/run/lbl-positioning demonstration. */
export function adaptLblPositioning(resp: any) {
  const truth: { position: number[] }[] = resp?.true_trajectory;
  const estimates: (number[] | null)[] = resp?.lbl_positions;
  const beacons: number[][] = resp?.transponder_positions;
  const flags: boolean[] = resp?.valid_flags;
  if (!Array.isArray(truth) || !truth.length || !truth.every(t => position(t?.position)) ||
      !Array.isArray(estimates) || estimates.length !== truth.length ||
      !Array.isArray(flags) || flags.length !== truth.length ||
      !flags.every((valid, i) => typeof valid === 'boolean' && (!valid || position(estimates[i]))) ||
      !Array.isArray(beacons) || !beacons.length || !beacons.every(position) ||
      !grid(resp.gdop_grid, resp.gdop_x, resp.gdop_y) ||
      !Array.isArray(resp.gdops) || resp.gdops.length !== truth.length ||
      !Number.isFinite(resp.cep_m)) {
    throw new Error('The LBL simulation returned incomplete measurements or geometry.');
  }

  const fixes: number[][] = [];
  const errors: number[] = [];
  const gdops: number[] = [];
  estimates.forEach((fix, i) => {
    if (!flags[i] || !fix) return;
    fixes.push(eastNorth(fix));
    const reference = truth[i].position;
    errors.push(Math.hypot(fix[0] - reference[0], fix[1] - reference[1]));
    if (Number.isFinite(resp.gdops[i])) gdops.push(resp.gdops[i]);
  });
  if (!fixes.length) throw new Error('The LBL simulation returned no valid fixes.');
  const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;
  return {
    true_positions: truth.map(t => eastNorth(t.position)),
    estimated_positions: fixes,
    position_errors: errors,
    transponder_positions: beacons.map(eastNorth),
    // The server indexes the grid by [north][east]. Plotly uses z[y][x].
    gdop_grid: resp.gdop_grid,
    gdop_x: resp.gdop_y,
    gdop_y: resp.gdop_x,
    average_gdop: gdops.length ? mean(gdops) : null,
    average_position_error_m: mean(errors),
    cep_m: resp.cep_m,
  };
}

/** /simulations/run/full-fusion reports horizontal error and sqrt(P_nn + P_ee). */
export function adaptFullFusion(resp: any) {
  const errors = resp?.errors;
  type State = { position: number[]; time: number };
  const truth: State[] = resp?.true_trajectory;
  const ekf: State[] = resp?.ekf_trajectory;
  const counts = resp?.measurement_counts;
  const sigma: number[] = errors?.position_uncertainty_1sigma_m;
  if (!Array.isArray(truth) || !truth.length || !truth.every(t => position(t?.position)) ||
      !Array.isArray(ekf) || ekf.length !== truth.length ||
      !ekf.every(t => Number.isFinite(t?.time) && position(t?.position)) ||
      ![errors?.ins_horizontal_error_m, errors?.ekf_horizontal_error_m, sigma]
        .every(values => numbers(values, truth.length) && values.every(v => v >= 0)) ||
      ![errors?.ekf_final_error_m, errors?.ekf_rms_error_m].every(Number.isFinite) ||
      ![counts?.dvl_updates, counts?.lbl_updates, counts?.pressure_updates]
        .every(n => Number.isInteger(n) && n >= 0)) {
    throw new Error('The fusion simulation returned incomplete error or update histories.');
  }
  return {
    time_s: ekf.map(state => state.time),
    true_trajectory: truth.map(state => eastNorth(state.position)),
    ekf_trajectory: ekf.map(state => eastNorth(state.position)),
    position_error_m: errors.ekf_horizontal_error_m,
    ins_error_m: errors.ins_horizontal_error_m,
    position_uncertainty_3sigma: sigma.map(s => 3 * s),
    covariance_trace: sigma.map(s => s * s),
    final_position_error_m: errors.ekf_final_error_m,
    rms_position_error_m: errors.ekf_rms_error_m,
    max_position_error_m: Math.max(...errors.ekf_horizontal_error_m),
    measurement_counts: counts,
  };
}

/** /simulations/run/tan has north-major terrain rows and ten-second samples. */
export function adaptTan(resp: any, duration: number) {
  const terrain = resp?.terrain;
  const path = resp?.trajectory;
  const ins = resp?.ins_estimate;
  const tan = resp?.tan_estimate;
  const errors = resp?.errors;
  const metrics = resp?.metrics;
  const steps = duration / 10;
  if (!grid(terrain?.z, terrain?.x, terrain?.y) ||
      ![path?.x, path?.y, path?.z, ins?.x, ins?.y, tan?.x, tan?.y, errors?.ins, errors?.tan]
        .every(values => numbers(values, steps)) ||
      ![metrics?.ins_final_error_m, metrics?.tan_final_error_m, metrics?.tan_rms_error_m]
        .every(Number.isFinite) || !Number.isInteger(metrics?.num_tercom_fixes)) {
    throw new Error('The terrain simulation returned incomplete samples or a mismatched duration.');
  }
  return {
    terrain: { x: terrain.y, y: terrain.x, z: terrain.z },
    trajectory: { x: path.y, y: path.x, z: path.z },
    ins: { x: ins.y, y: ins.x },
    tan: { x: tan.y, y: tan.x },
    errors,
    time_s: Array.from({ length: steps }, (_, i) => i * 10),
    finalINSError: metrics.ins_final_error_m,
    finalTANError: metrics.tan_final_error_m,
    rmsError: metrics.tan_rms_error_m,
    acceptedFixes: metrics.num_tercom_fixes,
  };
}

/** /simulations/run/monte-carlo (real batch engine) → Monte-Carlo page shape */
export function adaptMonteCarlo(resp: any) {
  const stats = resp?.report?.detailed_statistics ?? {};
  const finalVectors: number[][] = resp?.results?.final_errors ?? [];
  const driftPercents: number[] = resp?.results?.drift_percentages ?? [];
  const samples: any[] = resp?.sample_trajectories ?? [];
  if (!finalVectors.length || finalVectors.length !== driftPercents.length ||
      !finalVectors.every((v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite)) ||
      !driftPercents.every(Number.isFinite) ||
      ![stats.final_error_mean_m, stats.final_error_std_m, stats.cep_50_m,
        stats.r95_m, stats.drift_mean_percent].every(Number.isFinite)) {
    throw new Error('The Monte Carlo simulation returned incomplete error statistics.');
  }

  const runs = finalVectors.map((e, i) => ({
    // Backend vectors are [north, east, down]; page plots x=east, y=north
    finalX: e[1],
    finalY: e[0],
    finalError: Math.hypot(e[0], e[1]),
    driftPercent: driftPercents[i],
  }));

  return {
    runs,
    samples,
    finalErrors: runs.map((r) => r.finalError),
    driftPercents,
    stats: {
      meanError: stats.final_error_mean_m,
      stdError: stats.final_error_std_m,
      cep50: stats.cep_50_m,
      cep95: stats.r95_m,
      meanDrift: stats.drift_mean_percent,
    },
  };
}
