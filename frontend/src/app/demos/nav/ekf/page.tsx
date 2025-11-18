'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function EKFFusionPage() {
  const [duration, setDuration] = useState(1800);
  const [useDVL, setUseDVL] = useState(true);
  const [useLBL, setUseLBL] = useState(true);
  const [processNoise, setProcessNoise] = useState(0.01);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/simulations/ekf-fusion', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          duration_s: duration,
          use_dvl: useDVL,
          use_lbl: useLBL,
          process_noise: processNoise,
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
        <h1 className="text-3xl font-bold">EKF Sensor Fusion</h1>
        <p className="text-muted-foreground">
          Extended Kalman Filter for multi-sensor navigation (INS/DVL/LBL)
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>EKF parameters</CardDescription>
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
                max={3600}
              />
            </div>

            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <Label htmlFor="useDVL">Use DVL</Label>
                <Switch
                  id="useDVL"
                  checked={useDVL}
                  onCheckedChange={setUseDVL}
                />
              </div>

              <div className="flex items-center justify-between">
                <Label htmlFor="useLBL">Use LBL</Label>
                <Switch
                  id="useLBL"
                  checked={useLBL}
                  onCheckedChange={setUseLBL}
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label>Process Noise: {processNoise.toFixed(4)}</Label>
              <Slider
                value={[processNoise * 1000]}
                onValueChange={(value) => setProcessNoise(value[0] / 1000)}
                min={0.1}
                max={50}
                step={0.1}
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
                    <span className="text-muted-foreground">Final Position Error:</span>
                    <span>{simulationData.final_position_error_m.toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">RMS Error:</span>
                    <span>{simulationData.rms_position_error_m.toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Max Error:</span>
                    <span>{simulationData.max_position_error_m.toFixed(2)}m</span>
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
                  <CardTitle>Position Error with Uncertainty Bounds</CardTitle>
                  <CardDescription>EKF estimates with 3σ covariance bounds</CardDescription>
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
                        name: '3σ Bound',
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
                      xaxis: { title: 'X (m)' },
                      yaxis: { title: 'Y (m)', scaleanchor: 'x' },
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
                    <CardTitle>Innovation Sequence</CardTitle>
                    <CardDescription>Measurement residuals</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.time_s,
                          y: simulationData.innovations,
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Innovation',
                          marker: { color: '#8b5cf6', size: 3 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Innovation', zeroline: true },
                        margin: { l: 50, r: 30, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Covariance Trace</CardTitle>
                    <CardDescription>Filter convergence</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.time_s,
                          y: simulationData.covariance_trace,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'Trace(P)',
                          line: { color: '#f59e0b', width: 2 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Trace(P)', type: 'log' },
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
