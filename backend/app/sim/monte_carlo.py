"""
Monte Carlo simulation engine for statistical performance analysis.

Runs multiple randomized simulations to compute CEP, drift statistics, and confidence intervals.
"""
import numpy as np
from typing import Dict, List, Any, Callable, Optional
from numpy.typing import NDArray
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, asdict
import multiprocessing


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
        n_workers: Number of parallel workers (None = use CPU count)
    """
    n_runs: int = 100
    randomize_biases: bool = True
    randomize_noise: bool = True
    randomize_initial_conditions: bool = True
    randomize_environment: bool = False
    seed_base: int = 42
    parallel: bool = True
    n_workers: Optional[int] = None


@dataclass
class MonteCarloResults:
    """
    Results from Monte Carlo simulation.

    Attributes:
        n_runs: Number of runs completed
        final_errors: Array of final position errors (N, 3) - [north, east, down]
        drift_percentages: Array of drift percentages (N,)
        cep_values: Array of CEP values (N,)
        summary_statistics: Dictionary with statistical summaries
        individual_results: List of individual run results (optional)
    """
    n_runs: int
    final_errors: NDArray[np.float64]
    drift_percentages: NDArray[np.float64]
    cep_values: NDArray[np.float64]
    summary_statistics: Dict[str, float]
    individual_results: Optional[List[Dict]] = None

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

        # Compute statistics
        summary_stats = self._compute_summary_statistics(results)

        # Extract key metrics
        final_errors = np.array([r['final_horizontal_error_m'] for r in results])
        drift_percentages = np.array([r.get('drift_percent', 0.0) for r in results])
        cep_values = np.array([r.get('cep_m', 0.0) for r in results])

        # Build final errors array
        final_errors_3d = np.zeros((len(results), 3))
        for i, r in enumerate(results):
            if 'final_position_error' in r:
                final_errors_3d[i] = r['final_position_error']

        return MonteCarloResults(
            n_runs=len(results),
            final_errors=final_errors_3d,
            drift_percentages=drift_percentages,
            cep_values=cep_values,
            summary_statistics=summary_stats,
            individual_results=results if len(results) < 50 else None  # Don't store all if many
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
        n_workers = self.config.n_workers or multiprocessing.cpu_count()

        results = []
        completed = 0

        with ProcessPoolExecutor(max_workers=n_workers) as executor:
            # Submit all jobs
            futures = {}
            for run_idx in range(self.config.n_runs):
                run_config = self._create_run_config(base_config, run_idx)
                future = executor.submit(simulation_function, run_config)
                futures[future] = run_idx

            # Collect results as they complete
            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)

                    completed += 1
                    if progress_callback:
                        progress_callback(completed, self.config.n_runs)

                except Exception as e:
                    print(f"Run {futures[future]} failed: {e}")
                    # Add placeholder result for failed run
                    results.append({
                        'error': str(e),
                        'final_horizontal_error_m': np.nan,
                        'drift_percent': np.nan,
                    })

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
        run_config = base_config.copy()

        # Set seed
        run_config['seed'] = self.config.seed_base + run_idx
        run_config['run_index'] = run_idx

        # Randomize parameters
        rng = np.random.default_rng(self.config.seed_base + run_idx)

        if self.config.randomize_biases:
            # Per-run bias randomization happens inside IMUSimulator: with a
            # distinct seed per run, initial biases are drawn from the IMU
            # grade's own bias-instability spec. The previous hardcoded
            # sigma (0.01 m/s^2 accel, 0.001 rad/s gyro) was ~100x a
            # tactical-grade spec and blew final errors up to hundreds of km.
            pass

        if self.config.randomize_noise:
            # Slight variations in noise levels (±20%)
            if 'imu_config' not in run_config:
                run_config['imu_config'] = {}

            noise_factor = rng.uniform(0.8, 1.2)
            run_config['imu_config']['noise_factor'] = noise_factor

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

    def _compute_summary_statistics(self, results: List[Dict]) -> Dict[str, float]:
        """
        Compute summary statistics from Monte Carlo results.

        Args:
            results: List of individual run results

        Returns:
            Dictionary with summary statistics
        """
        # Filter out failed runs (NaN values)
        valid_results = [r for r in results if not np.isnan(r.get('final_horizontal_error_m', np.nan))]

        if len(valid_results) == 0:
            return {'error': 'All runs failed'}

        # Extract metrics
        final_errors = np.array([r['final_horizontal_error_m'] for r in valid_results])
        drift_percentages = np.array([r.get('drift_percent', 0.0) for r in valid_results])

        # Compute statistics
        stats = {
            'n_valid_runs': len(valid_results),
            'n_failed_runs': len(results) - len(valid_results),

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
            'success_rate_2pct': np.sum(drift_percentages < 2.0) / len(valid_results) * 100,

            # Success rate (< 0.5% drift)
            'success_rate_0.5pct': np.sum(drift_percentages < 0.5) / len(valid_results) * 100,
        }

        return stats


def _ins_drift_run(run_config: Dict[str, Any]) -> Dict[str, Any]:
    """Single INS-drift run. Module-level so ProcessPoolExecutor can pickle it."""
    from app.sim.runner import run_simulation

    run_config['simulation_type'] = 'ins_drift'
    result = run_simulation(run_config)
    position_errors = result['errors'].get('position_errors') or [[0.0, 0.0, 0.0]]
    return {
        'final_horizontal_error_m': result['errors']['final_horizontal_error_m'],
        'drift_percent': result['errors']['drift_percent'],
        'distance_traveled_m': result['errors']['distance_traveled_m'],
        'rms_horizontal_error_m': result['errors']['rms_horizontal_error_m'],
        'final_position_error': list(position_errors[-1]),
    }


def _dvl_aiding_run(run_config: Dict[str, Any]) -> Dict[str, Any]:
    """Single DVL-aiding run. Module-level so ProcessPoolExecutor can pickle it."""
    from app.sim.runner import run_simulation

    run_config['simulation_type'] = 'dvl_aiding'
    result = run_simulation(run_config)
    try:
        aided_last = result['aided_trajectory'][-1]['position']
        true_last = result['true_trajectory'][-1]['position']
        final_vec = [aided_last[i] - true_last[i] for i in range(3)]
    except (KeyError, IndexError):
        final_vec = [0.0, 0.0, 0.0]
    return {
        'final_horizontal_error_m': result['improvement']['dvl_aided_final_error_m'],
        'drift_percent': result['improvement']['dvl_aided_drift_percent'],
        'improvement_factor': result['improvement']['improvement_factor'],
        'distance_traveled_m': result['improvement']['distance_traveled_m'],
        'final_position_error': final_vec,
    }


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
    # Filter out NaN values for final errors
    errors_flat = final_errors[:, 0:2].flatten()
    valid_errors = errors_flat[~np.isnan(errors_flat)]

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
            super().__init__(MonteCarloConfig(
                n_runs=getattr(config, 'num_runs', 100),
                parallel=getattr(config, 'parallel', False),
                seed_base=getattr(config, 'seed', 42) or 42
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
        from app.sim.runner import run_simulation

        def simulation_function(run_config: Dict[str, Any]) -> Dict[str, Any]:
            """Single simulation run."""
            result = run_simulation(run_config)
            return {
                'final_horizontal_error_m': result.get('errors', {}).get('final_horizontal_error_m', 0),
                'drift_percent': result.get('errors', {}).get('drift_percent', 0),
                'distance_traveled_m': result.get('errors', {}).get('distance_traveled_m', 0),
            }

        results = self.run_batch(simulation_function, self.base_config, progress_callback)

        # Convert results to dictionary format expected by tasks
        return {
            'n_runs': results.n_runs,
            'cep_50': results.summary_statistics.get('cep_50_m'),
            'cep_95': results.summary_statistics.get('r95_m'),
            'mean_final_error': results.summary_statistics.get('final_error_mean_m'),
            'std_final_error': results.summary_statistics.get('final_error_std_m'),
            'summary_statistics': results.summary_statistics,
        }
