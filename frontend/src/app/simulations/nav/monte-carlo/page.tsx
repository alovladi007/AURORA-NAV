'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';
import { adaptMonteCarlo } from '@/lib/sim-adapters';

export default function MonteCarloPage() {
  const [numRuns, setNumRuns] = useState(50);
  const [missionDuration, setMissionDuration] = useState(600);
  const [gyroNoise, setGyroNoise] = useState(0.01);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);

  const runSimulation = async () => {
    setIsLoading(true);
    setError(null);
    setProgress(10);

    try {
      // One call to the REAL backend Monte Carlo batch engine: parallel
      // runs with per-seed randomized IMU realizations, CEP statistics
      // computed server-side, plus genuine sample error trajectories.
      const speed = 2.0; // m/s survey speed
      const response = await apiPost(SIMULATION_API.MONTE_CARLO, {
        simulation_type: 'ins_drift',
        n_runs: numRuns,
        seed: 42,
        trajectory: {
          dt: 1.0,
          start: [0, 0],
          end: [speed * missionDuration, 0],
          speed,
        },
        // Slider scales IMU noise relative to the tactical-grade default
        imu_config: { noise_factor: Math.max(gyroNoise / 0.01, 0.1) },
        sample_trajectories: 10,
      });
      setProgress(90);
      setSimulationData(adaptMonteCarlo(response));
      setProgress(100);
    } catch (err) {
      console.error('Monte Carlo simulation failed:', err);
      setError(err instanceof Error ? err.message : 'Simulation failed');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Monte Carlo Navigation Uncertainty Analysis</h1>
        <p className="text-muted-foreground">
          Run multiple simulations with random noise to analyze navigation error distributions and uncertainty.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set Monte Carlo parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="runs">Number of Runs</Label>
              <Input
                id="runs"
                type="number"
                value={numRuns}
                onChange={(e) => setNumRuns(parseInt(e.target.value))}
                min={10}
                max={200}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="duration">Mission Duration (seconds)</Label>
              <Input
                id="duration"
                type="number"
                value={missionDuration}
                onChange={(e) => setMissionDuration(parseInt(e.target.value))}
                min={60}
                max={3600}
              />
            </div>

            <div className="space-y-2">
              <Label>Gyro Noise (rad/s): {gyroNoise.toFixed(4)}</Label>
              <Slider
                value={[gyroNoise * 1000]}
                onValueChange={(value) => setGyroNoise(value[0] / 1000)}
                min={0.1}
                max={50}
                step={0.1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? `Running... ${progress}%` : 'Run Monte Carlo Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Statistics</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Mean Error:</span>
                    <span>{(simulationData?.stats?.meanError ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Std Dev:</span>
                    <span>{(simulationData?.stats?.stdError ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">CEP 50%:</span>
                    <span>{(simulationData?.stats?.cep50 ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">CEP 95%:</span>
                    <span>{(simulationData?.stats?.cep95 ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Mean Drift:</span>
                    <Badge variant="secondary">{(simulationData?.stats?.meanDrift ?? 0).toFixed(2)}%</Badge>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {error ? (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-red-700">
                  <p className="font-semibold">Error running simulation</p>
                  <p className="text-sm mt-2">{error}</p>
                  <Button onClick={runSimulation} className="mt-4">Try Again</Button>
                </div>
              </CardContent>
            </Card>
          ) : simulationData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Trajectory Dispersion</CardTitle>
                  <CardDescription>
                    All {numRuns} simulation runs showing INS drift
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={simulationData.runs.slice(0, 50).map((run: any, idx: number) => ({
                      x: run.trajectory.x,
                      y: run.trajectory.y,
                      type: 'scatter',
                      mode: 'lines',
                      name: `Run ${idx + 1}`,
                      line: { width: 1 },
                      opacity: 0.4,
                      showlegend: false,
                    }))}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'X Position Error (m)' },
                      yaxis: { title: 'Y Position Error (m)', scaleanchor: 'x' },
                      showlegend: false,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Final Position Distribution</CardTitle>
                  <CardDescription>Scatter plot of final positions from all runs</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.runs.map((r: any) => r.finalX),
                        y: simulationData.runs.map((r: any) => r.finalY),
                        type: 'scatter',
                        mode: 'markers',
                        marker: {
                          size: 8,
                          color: simulationData.runs.map((r: any) => r.finalError),
                          colorscale: 'Viridis',
                          showscale: true,
                          colorbar: { title: 'Error (m)' },
                        },
                        name: 'Final Positions',
                      },
                      {
                        x: [0],
                        y: [0],
                        type: 'scatter',
                        mode: 'markers',
                        marker: { size: 12, color: '#ef4444', symbol: 'x' },
                        name: 'True Position',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'X Error (m)' },
                      yaxis: { title: 'Y Error (m)', scaleanchor: 'x' },
                      showlegend: true,
                      margin: { l: 60, r: 60, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Error Distribution</CardTitle>
                    <CardDescription>Histogram of final position errors</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.finalErrors,
                          type: 'histogram',
                          nbinsx: 20,
                          marker: { color: '#3b82f6' },
                          name: 'Position Error',
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Final Error (m)' },
                        yaxis: { title: 'Count' },
                        showlegend: false,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Drift Percentage</CardTitle>
                    <CardDescription>Distribution of drift as % of distance</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.driftPercents,
                          type: 'histogram',
                          nbinsx: 20,
                          marker: { color: '#10b981' },
                          name: 'Drift %',
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Drift (%)' },
                        yaxis: { title: 'Count' },
                        showlegend: false,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Statistical Summary</CardTitle>
                  <CardDescription>Monte Carlo uncertainty analysis results</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-4 gap-4">
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{(simulationData?.stats?.meanError ?? 0).toFixed(1)}m</div>
                      <div className="text-xs text-muted-foreground">Mean Error</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{(simulationData?.stats?.cep50 ?? 0).toFixed(1)}m</div>
                      <div className="text-xs text-muted-foreground">CEP 50%</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{(simulationData?.stats?.cep95 ?? 0).toFixed(1)}m</div>
                      <div className="text-xs text-muted-foreground">CEP 95%</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{(simulationData?.stats?.meanDrift ?? 0).toFixed(2)}%</div>
                      <div className="text-xs text-muted-foreground">Mean Drift</div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and run simulation to see Monte Carlo results</p>
                  <p className="text-sm mt-2">
                    Monte Carlo analysis reveals uncertainty distributions and confidence bounds
                  </p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
