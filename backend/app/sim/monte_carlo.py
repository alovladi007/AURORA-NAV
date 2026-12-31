"""
Monte Carlo simulation engine for statistical performance analysis.

Runs multiple randomized simulations to compute CEP, drift statistics, and confidence intervals.
"""
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
from copy import deepcopy
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Optional

import numpy as np
from numpy.typing import NDArray

from app.sim.demo_inputs import DemoInputs


@dataclass
class MonteCarloConfig:
    """
    Configuration for Monte Carlo simulation.

    Attributes:
        n_runs: Number of Monte Carlo runs
        randomize_biases: Whether to randomize IMU biases
        randomize_noise: Whether to randomize sensor noise levels
        randomize_initial_conditions: Whether to randomize initial position/attitude
        randomize_environment: Whether to randomize environmental parameters
        seed_base: Base seed for reproducibility
        parallel: Whether to run in parallel
        n_workers: Number of parallel workers (default up to four)
        sample_trajectories: First runs for which to retain a decimated error trace
    """
    n_runs: int = 100
    randomize_biases: bool = True
    randomize_noise: bool = True
    randomize_initial_conditions: bool = True
    randomize_environment: bool = False
    seed_base: int = 42
    parallel: bool = True
    n_workers: Optional[int] = None
    sample_trajectories: int = 0

    def __post_init__(self) -> None:
        if type(self.n_runs) is not int or self.n_runs < 1:
            raise ValueError("n_runs must be a positive integer")
        if type(self.seed_base) is not int or self.seed_base < 0:
            raise ValueError("seed must be a nonnegative integer")
        if type(self.sample_trajectories) is not int or self.sample_trajectories < 0:
            raise ValueError("sample_trajectories must be a nonnegative integer")
        self.sample_trajectories = min(self.sample_trajectories, self.n_runs, 20)
        for option in ("parallel", "randomize_biases", "randomize_noise",
                       "randomize_initial_conditions", "randomize_environment"):
            if type(getattr(self, option)) is not bool:
                raise ValueError(f"{option} must be a boolean")

    @classmethod
    def from_request(cls, config: dict, *, queued: bool = False) -> "MonteCarloConfig":
        """Validate the shared API contract before starting a pool or scheduling a job."""
        sim_type = config.get("simulation_type", "ins_drift")
        _simulation_function(sim_type)
        DemoInputs.parse(config, dvl=sim_type == "dvl_aiding")
        if "n_runs" in config and "num_runs" in config and config["n_runs"] != config["num_runs"]:
            raise ValueError("Conflicting n_runs and num_runs")
        return cls(
            n_runs=config.get("n_runs", config.get("num_runs", 100)),
            randomize_biases=config.get("randomize_biases", True),
            randomize_noise=config.get("randomize_noise", True),
            randomize_initial_conditions=config.get("randomize_initial_conditions", True),
            parallel=False if queued else config.get("parallel", True),
            seed_base=config.get("seed", 42),
            sample_trajectories=0 if queued else config.get("sample_trajectories", 10),
        )


@dataclass
class MonteCarloResults:
    """
    Results from Monte Carlo simulation.

    Attributes:
        n_runs: Number of runs completed
        final_errors: Array of final position errors (N, 3) - [north, east, down]
        drift_percentages: Array of drift percentages (N,)
        cep_values: Horizontal error radii used for the sample CEP (N,)
        summary_statistics: Dictionary with statistical summaries
        individual_results: List of individual run results (optional)
    """
    n_runs: int
    final_errors: NDArray[np.float64]
    drift_percentages: NDArray[np.float64]
    cep_values: NDArray[np.float64]
    summary_statistics: Dict[str, float]
    individual_results: Optional[List[Dict]] = None
    sample_trajectories: List[Dict] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'n_runs': self.n_runs,
            'final_errors': self.final_errors.tolist(),
            'drift_percentages': self.drift_percentages.tolist(),
            'cep_values': self.cep_values.tolist(),
            'summary_statistics': self.summary_statistics,
        }


class MonteCarloEngine:
    """
    Monte Carlo simulation engine.

    Runs multiple randomized simulations and computes statistics.
    """

    def __init__(self, config: MonteCarloConfig):
        """
        Initialize Monte Carlo engine.

        Args:
            config: Monte Carlo configuration
        """
        self.config = config

    def run_batch(self,
                  simulation_function: Callable,
                  base_config: Dict[str, Any],
                  progress_callback: Optional[Callable] = None) -> MonteCarloResults:
        """
        Run batch of Monte Carlo simulations.

        Args:
            simulation_function: Function that runs single simulation
            base_config: Base configuration for simulations
            progress_callback: Optional callback for progress updates

        Returns:
            MonteCarloResults with aggregated statistics
        """
        if self.config.parallel and self.config.n_runs > 1:
            results = self._run_parallel(simulation_function, base_config, progress_callback)
        else:
            results = self._run_sequential(simulation_function, base_config, progress_callback)

        # A missing metric cannot stand for a perfect simulation. Fail the
        # batch explicitly instead of exporting invented zeros or JSON NaNs.
        final_errors = np.asarray([r['final_horizontal_error_m'] for r in results], dtype=float)
        drift_percentages = np.asarray([r['drift_percent'] for r in results], dtype=float)
        final_errors_3d = np.asarray([r['final_position_error'] for r in results], dtype=float)
        if final_errors_3d.shape != (len(results), 3) or not all(
            np.isfinite(a).all() for a in (final_errors, drift_percentages, final_errors_3d)
        ):
            raise RuntimeError("Simulation returned incomplete or non-finite errors")

        return MonteCarloResults(
            n_runs=len(results),
            final_errors=final_errors_3d,
            drift_percentages=drift_percentages,
            cep_values=final_errors,
            summary_statistics=self._compute_summary_statistics(final_errors, drift_percentages),
            individual_results=results if len(results) < 50 else None,
            sample_trajectories=[r["sample"] for r in results if "sample" in r],
        )

    def _run_sequential(self,
                        simulation_function: Callable,
                        base_config: Dict[str, Any],
                        progress_callback: Optional[Callable]) -> List[Dict]:
        """Run simulations sequentially."""
        results = []

        for run_idx in range(self.config.n_runs):
            # Create config for this run
            run_config = self._create_run_config(base_config, run_idx)

            # Run simulation
            result = simulation_function(run_config)

            # Store result
            results.append(result)

            # Progress callback
            if progress_callback:
                progress_callback(run_idx + 1, self.config.n_runs)

        return results

    def _run_parallel(self,
                      simulation_function: Callable,
                      base_config: Dict[str, Any],
                      progress_callback: Optional[Callable]) -> List[Dict]:
        """Run simulations in parallel."""
        n_workers = min(self.config.n_runs, self.config.n_workers or min(4, multiprocessing.cpu_count()))

        results = [{} for _ in range(self.config.n_runs)]
        completed = 0

        with ProcessPoolExecutor(max_workers=n_workers) as executor:
            # Submit all jobs
            futures = {}
            for run_idx in range(self.config.n_runs):
                run_config = self._create_run_config(base_config, run_idx)
                future = executor.submit(simulation_function, run_config)
                futures[future] = run_idx

            # Report completion promptly, but preserve seed order for charts.
            for future in as_completed(futures):
                results[futures[future]] = future.result()
                completed += 1
                if progress_callback:
                    progress_callback(completed, self.config.n_runs)

        return results

    def _create_run_config(self,
                           base_config: Dict[str, Any],
                           run_idx: int) -> Dict[str, Any]:
        """
        Create configuration for single Monte Carlo run.

        Randomizes parameters based on config settings.

        Args:
            base_config: Base configuration
            run_idx: Run index

        Returns:
            Configuration for this run
        """
        # Copy base config
        run_config = deepcopy(base_config)

        # Set seed
        run_config['seed'] = self.config.seed_base + run_idx
        run_config['run_index'] = run_idx
        run_config['_include_sample'] = run_idx < self.config.sample_trajectories

        # Randomize parameters
        rng = np.random.default_rng(self.config.seed_base + run_idx)

        if not self.config.randomize_biases:
            # IMUSimulator draws grade-specific initial biases when omitted.
            imu = run_config.setdefault('imu_config', {})
            imu.setdefault('accel_bias_init', [0.0, 0.0, 0.0])
            imu.setdefault('gyro_bias_init', [0.0, 0.0, 0.0])

        if self.config.randomize_noise:
            # Slight variations in noise levels (±20%)
            imu = run_config.setdefault('imu_config', {})
            imu['noise_factor'] = imu.get('noise_factor', 1.0) * rng.uniform(0.8, 1.2)

        if self.config.randomize_initial_conditions:
            # Random initial heading, small position offset
            if 'initial_conditions' not in run_config:
                run_config['initial_conditions'] = {}

            run_config['initial_conditions']['heading_error_deg'] = rng.normal(0, 0.5)
            run_config['initial_conditions']['position_error_m'] = rng.normal(0, 1.0, 2).tolist()

        if self.config.randomize_environment:
            # Environmental variations (currents, SVP, etc.)
            if 'environment' not in run_config:
                run_config['environment'] = {}

            run_config['environment']['current_north'] = rng.normal(0, 0.1)
            run_config['environment']['current_east'] = rng.normal(0, 0.1)

        return run_config

    @staticmethod
    def _compute_summary_statistics(final_errors: np.ndarray, drift_percentages: np.ndarray) -> Dict[str, float]:
        """Compute statistics only after every run has returned valid errors."""
        stats = {
            'n_valid_runs': len(final_errors),
            'n_failed_runs': 0,

            # Final error statistics
            'final_error_mean_m': np.mean(final_errors),
            'final_error_median_m': np.median(final_errors),
            'final_error_std_m': np.std(final_errors),
            'final_error_min_m': np.min(final_errors),
            'final_error_max_m': np.max(final_errors),
            'final_error_p95_m': np.percentile(final_errors, 95),

            # CEP statistics
            'cep_50_m': np.median(final_errors),  # CEP is 50th percentile
            'r95_m': np.percentile(final_errors, 95),

            # Drift statistics
            'drift_mean_percent': np.mean(drift_percentages),
            'drift_median_percent': np.median(drift_percentages),
            'drift_std_percent': np.std(drift_percentages),
            'drift_max_percent': np.max(drift_percentages),

            # Success rate (< 2% drift)
            'success_rate_2pct': np.mean(drift_percentages < 2.0) * 100,

            # Success rate (< 0.5% drift)
            'success_rate_0.5pct': np.mean(drift_percentages < 0.5) * 100,
        }

        return stats


def _position_errors(result: dict, estimate: str, sample: bool) -> dict:
    """Keep the actual final vector and, optionally, up to 200 points including both endpoints."""
    truth = result['true_trajectory']
    estimated = result[estimate]
    if not truth or len(truth) != len(estimated):
        raise RuntimeError("Simulation returned incomplete trajectories")
    indices = np.linspace(0, len(truth) - 1, min(200, len(truth)), dtype=int) if sample else [-1]
    vectors = np.array([estimated[i]['position'] for i in indices]) - np.array(
        [truth[i]['position'] for i in indices]
    )
    metrics = {'final_position_error': vectors[-1].tolist()}
    if sample:
        metrics['sample'] = {'x': vectors[:, 1].tolist(), 'y': vectors[:, 0].tolist()}
    return metrics


def _ins_drift_run(run_config: Dict[str, Any]) -> Dict[str, Any]:
    """Single INS-drift run. Module-level so ProcessPoolExecutor can pickle it."""
    from app.sim.runner import run_simulation

    run_config['simulation_type'] = 'ins_drift'
    result = run_simulation(run_config)
    return {
        'final_horizontal_error_m': result['errors']['final_horizontal_error_m'],
        'drift_percent': result['errors']['drift_percent'],
        'distance_traveled_m': result['errors']['distance_traveled_m'],
        'rms_horizontal_error_m': result['errors']['rms_horizontal_error_m'],
        **_position_errors(result, 'ins_trajectory', run_config.get('_include_sample', False)),
    }


def _dvl_aiding_run(run_config: Dict[str, Any]) -> Dict[str, Any]:
    """Single DVL-aiding run. Module-level so ProcessPoolExecutor can pickle it."""
    from app.sim.runner import run_simulation

    run_config['simulation_type'] = 'dvl_aiding'
    result = run_simulation(run_config)
    return {
        'final_horizontal_error_m': result['improvement']['dvl_aided_final_error_m'],
        'drift_percent': result['improvement']['dvl_aided_drift_percent'],
        'improvement_factor': result['improvement']['improvement_factor'],
        'distance_traveled_m': result['improvement']['distance_traveled_m'],
        **_position_errors(result, 'aided_trajectory', run_config.get('_include_sample', False)),
    }


class UnsupportedMonteCarloType(ValueError):
    """The specified simulation has no Monte Carlo metric extractor."""


def _simulation_function(sim_type: str) -> Callable:
    if sim_type == 'ins_drift':
        return _ins_drift_run
    if sim_type == 'dvl_aiding':
        return _dvl_aiding_run
    raise UnsupportedMonteCarloType(f"Unsupported simulation type for Monte Carlo: {sim_type}")


def run_monte_carlo(
    config: MonteCarloConfig,
    base_config: Dict[str, Any],
    progress_callback: Optional[Callable] = None,
) -> MonteCarloResults:
    """Use the same engine-specific metrics for direct and queued requests."""
    simulation = _simulation_function(base_config.get("simulation_type", "ins_drift"))
    return MonteCarloEngine(config).run_batch(simulation, base_config, progress_callback)


def run_monte_carlo_ins_drift(config: MonteCarloConfig,
                                base_simulation_config: Dict[str, Any]) -> MonteCarloResults:
    """
    Run Monte Carlo analysis for INS drift.

    Args:
        config: Monte Carlo configuration
        base_simulation_config: Base simulation parameters

    Returns:
        Monte Carlo results
    """
    engine = MonteCarloEngine(config)
    return engine.run_batch(_ins_drift_run, base_simulation_config)


def run_monte_carlo_dvl_aiding(config: MonteCarloConfig,
                                 base_simulation_config: Dict[str, Any]) -> MonteCarloResults:
    """
    Run Monte Carlo analysis for DVL-aided navigation.

    Args:
        config: Monte Carlo configuration
        base_simulation_config: Base simulation parameters

    Returns:
        Monte Carlo results
    """
    engine = MonteCarloEngine(config)
    return engine.run_batch(_dvl_aiding_run, base_simulation_config)


def _compute_safe_histograms(final_errors: np.ndarray, drift_percentages: np.ndarray) -> Dict[str, Any]:
    """
    Compute histograms safely, handling NaN values.

    Args:
        final_errors: Array of final position errors
        drift_percentages: Array of drift percentages

    Returns:
        Dictionary with histogram data
    """
    # The distribution uses one horizontal error radius per run.
    radii = np.linalg.norm(final_errors[:, :2], axis=1)
    valid_errors = radii[np.isfinite(radii)]

    # Filter out NaN values for drift
    valid_drift = drift_percentages[~np.isnan(drift_percentages)]

    result = {}

    # Compute error histogram if we have valid data
    if len(valid_errors) > 0:
        bins, edges = np.histogram(valid_errors, bins=20)
        result['final_errors_bins'] = bins.tolist()
        result['final_errors_edges'] = edges.tolist()
    else:
        result['final_errors_bins'] = []
        result['final_errors_edges'] = []

    # Compute drift histogram if we have valid data
    if len(valid_drift) > 0:
        bins, edges = np.histogram(valid_drift, bins=20)
        result['drift_bins'] = bins.tolist()
        result['drift_edges'] = edges.tolist()
    else:
        result['drift_bins'] = []
        result['drift_edges'] = []

    return result


def generate_monte_carlo_report(results: MonteCarloResults) -> Dict[str, Any]:
    """
    Generate comprehensive Monte Carlo report.

    Args:
        results: Monte Carlo results

    Returns:
        Report dictionary with plots and statistics
    """
    stats = results.summary_statistics

    report = {
        'executive_summary': {
            'n_runs': results.n_runs,
            'cep_50_m': stats.get('cep_50_m'),
            'r95_m': stats.get('r95_m'),
            'mean_drift_percent': stats.get('drift_mean_percent'),
            'success_rate_2pct': stats.get('success_rate_2pct'),
            'success_rate_0.5pct': stats.get('success_rate_0.5pct'),
        },
        'detailed_statistics': stats,
        'distributions': {
            'final_errors': results.final_errors.tolist(),
            'drift_percentages': results.drift_percentages.tolist(),
        },
        'histograms': _compute_safe_histograms(results.final_errors, results.drift_percentages)
    }

    return report


# Alias for backwards compatibility with tasks.py
class MonteCarloSimulator(MonteCarloEngine):
    """
    Monte Carlo simulator (alias for MonteCarloEngine).

    Provides a simplified interface for background tasks.
    """

    def __init__(self, config: MonteCarloConfig):
        """Initialize simulator with config."""
        # Handle the alternative config format from tasks.py
        if hasattr(config, 'num_runs'):
            # Old-style config with num_runs
            seed = getattr(config, 'seed', None)
            super().__init__(MonteCarloConfig(
                n_runs=getattr(config, 'num_runs', 100),
                parallel=getattr(config, 'parallel', False),
                seed_base=42 if seed is None else seed
            ))
            self.base_config = getattr(config, 'base_config', {})
        else:
            super().__init__(config)
            self.base_config = {}

    def run_analysis(self, progress_callback: Optional[Callable] = None) -> Dict[str, Any]:
        """
        Run Monte Carlo analysis and return results as dictionary.

        Args:
            progress_callback: Optional callback for progress updates

        Returns:
            Dictionary with analysis results
        """
        # Workers supply the run count and execution mode separately. Respect
        # the request's seed (including zero) and randomization options too.
        config = replace(
            self.config,
            seed_base=self.base_config.get('seed', self.config.seed_base),
            **{key: self.base_config[key] for key in (
                'randomize_biases', 'randomize_noise', 'randomize_initial_conditions'
            ) if key in self.base_config},
        )
        results = run_monte_carlo(config, self.base_config, progress_callback)

        # Convert results to dictionary format expected by tasks
        return {
            'n_runs': results.n_runs,
            'cep_50': results.summary_statistics.get('cep_50_m'),
            'cep_95': results.summary_statistics.get('r95_m'),
            'mean_final_error': results.summary_statistics.get('final_error_mean_m'),
            'std_final_error': results.summary_statistics.get('final_error_std_m'),
            'summary_statistics': results.summary_statistics,
        }
