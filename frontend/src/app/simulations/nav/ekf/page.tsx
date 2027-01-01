'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost, handleAPIError } from '@/lib/api-config';
import { adaptFullFusion } from '@/lib/sim-adapters';

export default function EKFFusionPage() {
  const [useDVL, setUseDVL] = useState(true);
  const [useLBL, setUseLBL] = useState(true);
  const [processNoise, setProcessNoise] = useState(0.5);
  const [simulationData, setSimulationData] = useState<ReturnType<typeof adaptFullFusion> | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearResults = () => {
    setSimulationData(null);
    setError(null);
  };

  const runSimulation = async () => {
    clearResults();
    setIsLoading(true);
    try {
      // The demo uses fewer than a million steps. A larger divisor skips updates.
      const response = await apiPost(SIMULATION_API.EKF_FUSION, {
        trajectory: { dt: 1.0 },
        seed: 42,
        dvl_rate_divisor: useDVL ? 2 : 1000000,
        lbl_rate_divisor: useLBL ? 2 : 1000000,
        position_noise: processNoise,
      });
      setSimulationData(adaptFullFusion(response));
    } catch (cause) {
      setError(handleAPIError(cause));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">EKF Sensor Fusion</h1>
        <p className="text-muted-foreground">
          Compare a simulated inertial track with a filter using pressure and optional DVL and LBL updates.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>EKF parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">

            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <Label htmlFor="useDVL">Use DVL</Label>
                <Switch
                  id="useDVL"
                  checked={useDVL}
                  disabled={isLoading}
                  onCheckedChange={value => { setUseDVL(value); clearResults(); }}
                />
              </div>

              <div className="flex items-center justify-between">
                <Label htmlFor="useLBL">Use LBL</Label>
                <Switch
                  id="useLBL"
                  checked={useLBL}
                  disabled={isLoading}
                  onCheckedChange={value => { setUseLBL(value); clearResults(); }}
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="position-noise">Position process noise · {processNoise.toFixed(2)} m</Label>
              <input id="position-noise" className="w-full accent-accent" type="range"
                value={processNoise} min="0.05" max="2.5" step="0.05" disabled={isLoading}
                onChange={e => { setProcessNoise(e.target.valueAsNumber); clearResults(); }} />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run Simulation'}
            </Button>

            {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Horizontal error</h3>
                <p className="text-sm text-muted-foreground">
                  Updates · DVL {simulationData.measurement_counts.dvl_updates},
                  LBL {simulationData.measurement_counts.lbl_updates},
                  pressure {simulationData.measurement_counts.pressure_updates}
                </p>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final Position Error:</span>
                    <span>{simulationData.final_position_error_m.toFixed(2)} m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">RMS Error:</span>
                    <span>{simulationData.rms_position_error_m.toFixed(2)} m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Max Error:</span>
                    <span>{simulationData.max_position_error_m.toFixed(2)} m</span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2 min-w-0 space-y-4">
          {simulationData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Horizontal error and uncertainty</CardTitle>
                  <CardDescription>The dashed reference is three times the square root of the horizontal covariance trace.</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.position_error_m,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Position Error',
                        line: { color: '#3b82f6', width: 2 },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.position_uncertainty_3sigma,
                        type: 'scatter',
                        mode: 'lines',
                        name: '3 × horizontal uncertainty',
                        line: { color: '#ef4444', width: 1, dash: 'dash' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Position Error (m)' },
                      showlegend: true,
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>2D Trajectory Comparison</CardTitle>
                  <CardDescription>True path vs EKF estimate</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.true_trajectory.map((p: number[]) => p[0]),
                        y: simulationData.true_trajectory.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'True Path',
                        line: { color: '#10b981', width: 2 },
                      },
                      {
                        x: simulationData.ekf_trajectory.map((p: number[]) => p[0]),
                        y: simulationData.ekf_trajectory.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'EKF Estimate',
                        line: { color: '#3b82f6', width: 2, dash: 'dot' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'East (m)' },
                      yaxis: { title: 'North (m)', scaleanchor: 'x' },
                      showlegend: true,
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Unaided INS error</CardTitle>
                    <CardDescription>Horizontal distance from the reference path</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.time_s,
                          y: simulationData.ins_error_m,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'INS error',
                          line: { color: '#8b5cf6', width: 2 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Error (m)', zeroline: true },
                        margin: { l: 50, r: 30, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Horizontal covariance trace</CardTitle>
                    <CardDescription>Sum of the estimated north and east position variances</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.time_s,
                          y: simulationData.covariance_trace,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'Horizontal variance',
                          line: { color: '#f59e0b', width: 2 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Variance (m²)' },
                        margin: { l: 50, r: 30, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>
              </div>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and run simulation to see results</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
