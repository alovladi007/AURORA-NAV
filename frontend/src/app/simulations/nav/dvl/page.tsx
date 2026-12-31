'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost, handleAPIError } from '@/lib/api-config';
import { adaptDvlAiding } from '@/lib/sim-adapters';

export default function DVLAidingPage() {
  const [duration, setDuration] = useState(1800);
  const [dvlNoise, setDvlNoise] = useState(0.005);
  const [altitude, setAltitude] = useState(50);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const valid = Number.isInteger(duration) && duration >= 60 && duration <= 3600 &&
    altitude >= 10 && altitude <= 500;

  const runSimulation = async () => {
    setIsLoading(true);
    setSimulationData(null);
    setError(null);
    try {
      const data = await apiPost(SIMULATION_API.DVL_AIDING, {
        duration_s: duration,
        dvl_noise_ms: dvlNoise,
        altitude_m: altitude,
        dt: 1.0,
      });
      setSimulationData(adaptDvlAiding(data));
    } catch (error) {
      setError(handleAPIError(error));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">DVL Aiding Comparison</h1>
        <p className="text-muted-foreground">
          Compare INS-only vs. DVL-aided navigation performance
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>One sample per second on a straight path. Noise is the per-axis standard deviation.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="duration">Duration (seconds)</Label>
              <Input
                id="duration"
                type="number"
                value={Number.isFinite(duration) ? duration : ''}
                onChange={(e) => setDuration(e.target.valueAsNumber)}
                min={60}
                max={3600}
              />
            </div>

            <div className="space-y-2">
              <Label>DVL Velocity Noise (m/s): {dvlNoise.toFixed(4)}</Label>
              <Slider
                value={[dvlNoise * 1000]}
                onValueChange={(value) => setDvlNoise(value[0] / 1000)}
                min={0.1}
                max={20}
                step={0.1}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="altitude">Height above seafloor (m)</Label>
              <Input
                id="altitude"
                type="number"
                value={Number.isFinite(altitude) ? altitude : ''}
                onChange={(e) => setAltitude(e.target.valueAsNumber)}
                min={10}
                max={500}
                step={10}
              />
              <p className="text-sm text-muted-foreground">
                The simulated DVL loses bottom lock above 200 m.
              </p>
            </div>

            {!valid && <p role="alert">Enter 60–3600 whole seconds and a height of 10–500 m.</p>}
            {error && <p role="alert">{error}</p>}
            <Button onClick={runSimulation} disabled={isLoading || !valid} className="w-full">
              {isLoading ? 'Running...' : 'Run Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <div className="text-sm space-y-1">
                  <p>
                    {simulationData.duration_s} s at {simulationData.dvl_config.altitude_m} m above the seafloor
                  </p>
                  <p>
                    {simulationData.measurement_counts.dvl_updates} of {simulationData.measurement_counts.dvl_attempts} DVL samples received
                  </p>
                  {simulationData.measurement_counts.dvl_updates === 0 && (
                    <p role="status">No bottom lock. Both estimates use INS alone.</p>
                  )}
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">INS-Only Error:</span>
                    <span className="font-medium text-red-700">
                      {(simulationData?.ins_only_final_error_m ?? 0).toFixed(2)}m
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">DVL-Aided Error:</span>
                    <span className="font-medium text-emerald-700">
                      {(simulationData?.dvl_aided_final_error_m ?? 0).toFixed(2)}m
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Improvement:</span>
                    <span className="font-medium">
                      {simulationData.improvement_factor === null ? 'Undefined' : `${simulationData.improvement_factor.toFixed(1)}×`}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2 space-y-4">
          {simulationData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Position Error Comparison</CardTitle>
                  <CardDescription>INS-only vs. DVL-aided navigation</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.ins_only_error_m,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'INS Only',
                        line: { color: '#ef4444', width: 2 },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.dvl_aided_error_m,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'DVL Aided',
                        line: { color: '#10b981', width: 2 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Position Error (m)', type: 'log' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>2D Trajectory Comparison</CardTitle>
                  <CardDescription>Estimated horizontal positions</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.ins_only_trajectory.map((p: number[]) => p[0]),
                        y: simulationData.ins_only_trajectory.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'INS Only',
                        line: { color: '#ef4444', width: 2 },
                      },
                      {
                        x: simulationData.dvl_aided_trajectory.map((p: number[]) => p[0]),
                        y: simulationData.dvl_aided_trajectory.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'DVL Aided',
                        line: { color: '#10b981', width: 2 },
                      },
                      {
                        x: [0],
                        y: [0],
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Start',
                        marker: { color: '#000000', size: 10, symbol: 'circle' },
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

              <Card>
                <CardHeader>
                  <CardTitle>DVL Measurements</CardTitle>
                  <CardDescription>Measured speed over time. Gaps indicate unavailable samples.</CardDescription>
                </CardHeader>
                <CardContent>
                  {simulationData.measurement_counts.dvl_updates === 0 ? (
                    <p>No measured speeds are available for this run.</p>
                  ) : <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.dvl_speed_m_s,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Measured Speed',
                        line: { color: '#3b82f6' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Speed (m/s)' },
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />}
                </CardContent>
              </Card>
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
