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

/** /simulations/run/lbl-positioning → LBL page shape */
export function adaptLblPositioning(resp: any) {
  const trueTraj: any[] = resp?.true_trajectory ?? [];
  const lblPos: any[] = resp?.lbl_positions ?? [];
  const gdops: number[] = (resp?.gdops ?? []).filter(
    (g: any) => typeof g === 'number' && Number.isFinite(g)
  );

  const estimated: number[][] = [];
  const errs: number[] = [];
  lblPos.forEach((p: any, i: number) => {
    const t = trueTraj[i];
    if (p && t) {
      estimated.push(p);
      errs.push(
        Math.hypot((p[0] ?? 0) - (t.position?.[0] ?? 0), (p[1] ?? 0) - (t.position?.[1] ?? 0))
      );
    }
  });

  const mean = (a: number[]) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0);

  return {
    ...resp,
    true_positions: trueTraj.map((s: any) => s.position ?? [0, 0, 0]),
    estimated_positions: estimated,
    position_errors: errs,
    transponder_positions: resp?.transponder_positions ?? [],
    gdop_grid: resp?.gdop_grid ?? [],
    gdop_x: resp?.gdop_x ?? [],
    gdop_y: resp?.gdop_y ?? [],
    average_gdop: mean(gdops),
    average_position_error_m: mean(errs),
    cep_m: resp?.cep_m ?? 0,
  };
}

/** /simulations/run/full-fusion (real 15-state EKF) → EKF page shape */
export function adaptFullFusion(resp: any) {
  const errors = resp?.errors ?? {};
  const trueTraj: any[] = resp?.true_trajectory ?? [];
  const ekfTraj: any[] = resp?.ekf_trajectory ?? [];
  const insErr: number[] = errors.ins_horizontal_error_m ?? [];
  const ekfErr: number[] = errors.ekf_horizontal_error_m ?? [];
  const sigma1: number[] = errors.position_uncertainty_1sigma_m ?? [];

  // Page plots [x, y] pairs; backend positions are [north, east, down]
  const pair = (s: any) => [s.position?.[1] ?? 0, s.position?.[0] ?? 0];

  return {
    ...resp,
    time_s: ekfTraj.map((s: any) => s.time),
    true_trajectory: trueTraj.map(pair),
    ekf_trajectory: ekfTraj.map(pair),
    position_error_m: ekfErr,
    ins_error_m: insErr,
    position_uncertainty_3sigma: sigma1.map((s) => 3 * s),
    covariance_trace: sigma1.map((s) => s * s),
    innovations: [],
    final_position_error_m: errors.ekf_final_error_m ?? 0,
    rms_position_error_m: errors.ekf_rms_error_m ?? 0,
    max_position_error_m: ekfErr.length ? Math.max(...ekfErr) : 0,
    improvement_factor: resp?.improvement?.position_improvement_factor ?? 0,
    drift_percent: resp?.improvement?.ekf_drift_percent ?? 0,
    measurement_counts: resp?.measurement_counts ?? {},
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
