'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';

// Dynamic import for Plotly to avoid SSR issues
const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function INSDriftSimulatorPage() {
  const [duration, setDuration] = useState(3600);
  const [gyroNoise, setGyroNoise] = useState(0.01);
  const [accelNoise, setAccelNoise] = useState(0.001);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/simulations/ins-drift', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          duration_s: duration,
          gyro_noise_rad_s: gyroNoise,
          accel_noise_m_s2: accelNoise,
          dt: 1.0,
        }),
      });

      if (!response.ok) {
        throw new Error('Simulation failed');
      }

      const data = await response.json();
      setSimulationData(data);
    } catch (error) {
      console.error('Error running simulation:', error);
      alert('Error running simulation. Make sure the backend is running.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">INS Drift Simulator</h1>
        <p className="text-muted-foreground">
          Simulate Inertial Navigation System drift over time due to sensor noise and bias.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set simulation parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="duration">Duration (seconds)</Label>
              <Input
                id="duration"
                type="number"
                value={duration}
                onChange={(e) => setDuration(parseInt(e.target.value))}
                min={60}
                max={7200}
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

            <div className="space-y-2">
              <Label>Accel Noise (m/s²): {accelNoise.toFixed(4)}</Label>
              <Slider
                value={[accelNoise * 1000]}
                onValueChange={(value) => setAccelNoise(value[0] / 1000)}
                min={0.01}
                max={10}
                step={0.01}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Duration:</span>
                    <span>{simulationData.duration_s}s</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Time Steps:</span>
                    <span>{simulationData.num_steps}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final Position Error:</span>
                    <span>{simulationData.final_position_error_m.toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final Velocity Error:</span>
                    <span>{simulationData.final_velocity_error_ms.toFixed(3)}m/s</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final Attitude Error:</span>
                    <span>{simulationData.final_attitude_error_deg.toFixed(3)}°</span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {simulationData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Position Drift</CardTitle>
                  <CardDescription>XYZ position error over time</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.position_error_m.map((p: number[]) => p[0]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'X Error',
                        line: { color: '#ef4444' },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.position_error_m.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Y Error',
                        line: { color: '#3b82f6' },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.position_error_m.map((p: number[]) => p[2]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Z Error',
                        line: { color: '#10b981' },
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
                  <CardTitle>2D Trajectory</CardTitle>
                  <CardDescription>Horizontal position drift (XY plane)</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.position_error_m.map((p: number[]) => p[0]),
                        y: simulationData.position_error_m.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'lines+markers',
                        marker: {
                          color: simulationData.time_s,
                          colorscale: 'Viridis',
                          showscale: true,
                          colorbar: { title: 'Time (s)' },
                          size: 4,
                        },
                        line: { color: 'rgba(100, 100, 100, 0.3)', width: 1 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'X Error (m)' },
                      yaxis: { title: 'Y Error (m)', scaleanchor: 'x' },
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Attitude Error</CardTitle>
                  <CardDescription>Roll, pitch, yaw drift over time</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.attitude_error_deg.map((a: number[]) => a[0]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Roll',
                        line: { color: '#ef4444' },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.attitude_error_deg.map((a: number[]) => a[1]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Pitch',
                        line: { color: '#3b82f6' },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.attitude_error_deg.map((a: number[]) => a[2]),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Yaw',
                        line: { color: '#10b981' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Attitude Error (deg)' },
                      showlegend: true,
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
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
