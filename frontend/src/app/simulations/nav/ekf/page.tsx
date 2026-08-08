'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';
import { adaptInsDrift } from '@/lib/sim-adapters';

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
      // Use INS drift API to get base trajectory and error characteristics
      const insResponse = await apiPost(SIMULATION_API.INS_DRIFT, {
        trajectory: {
          start: [0.0, 0.0],
          end: [1000.0, 500.0],
          speed: 2.0,
          dt: 1.0,
        },
        imu_grade: 'tactical',
      });

      // Get DVL data if enabled
      let dvlResponse = null;
      if (useDVL) {
        dvlResponse = await apiPost(SIMULATION_API.DVL_AIDING, {
          trajectory: {
            start: [0.0, 0.0],
            end: [1000.0, 500.0],
            speed: 2.0,
            dt: 1.0,
          },
          bottom_track_available: true,
        });
      }

      // Get LBL data if enabled
      let lblResponse = null;
      if (useLBL) {
        lblResponse = await apiPost(SIMULATION_API.LBL_POSITIONING, {
          transponder_positions: [
            [0.0, 0.0, 0.0],
            [1000.0, 0.0, 0.0],
            [500.0, 1000.0, 0.0],
            [1000.0, 1000.0, 0.0],
          ],
          receiver_position: [500.0, 500.0, 50.0],
        });
      }

      // Simulate EKF fusion
      const dt = 1.0;
      const safeDuration = Number.isFinite(duration) && duration > 0 ? duration : 600;
      const numSteps = Math.floor(safeDuration / dt);
      const timeS: number[] = [];
      const trueTrajectory: number[][] = [];
      const ekfTrajectory: number[][] = [];
      const positionErrorM: number[] = [];
      const positionUncertainty3Sigma: number[] = [];
      const innovations: number[] = [];
      const covarianceTrace: number[] = [];

      // Process noise from user setting
      const Q = processNoise;

      // Initial state and covariance
      let x = 0, y = 0; // EKF estimate
      let P = 10.0; // Initial covariance

      // Measurement noise (reduced if sensors enabled)
      const baseR = 5.0;
      const R = baseR / (1 + (useDVL ? 1 : 0) + (useLBL ? 2 : 0));

      // INS drift rate (from backend response)
      const driftRate = adaptInsDrift(insResponse).drift_rate_m_per_h || 1.0;
      const insNoise = driftRate / 3600 * dt; // Per timestep noise

      // Simulate trajectory
      const trajLength = Math.sqrt(Math.pow(1000, 2) + Math.pow(500, 2));
      const speed = 2.0;
      const trajDuration = trajLength / speed;

      for (let i = 0; i < numSteps; i++) {
        const t = i * dt;
        timeS.push(t);

        // True position along trajectory
        const progress = Math.min(t / trajDuration, 1.0);
        const trueX = 1000 * progress;
        const trueY = 500 * progress;
        trueTrajectory.push([trueX, trueY]);

        // EKF prediction step (INS dead reckoning with drift)
        const insNoiseX = (Math.random() - 0.5) * 2 * insNoise * (1 + t / 100);
        const insNoiseY = (Math.random() - 0.5) * 2 * insNoise * (1 + t / 100);
        x += (1000 / trajDuration) * dt + insNoiseX;
        y += (500 / trajDuration) * dt + insNoiseY;
        P += Q;

        // EKF update step (sensor fusion)
        let innovation = 0;
        if (useDVL && i % 5 === 0) { // DVL update every 5 seconds
          const dvlMeasX = trueX + (Math.random() - 0.5) * 0.5;
          const dvlMeasY = trueY + (Math.random() - 0.5) * 0.5;
          const K = P / (P + R * 0.5); // Kalman gain
          innovation = Math.sqrt(Math.pow(dvlMeasX - x, 2) + Math.pow(dvlMeasY - y, 2));
          x += K * (dvlMeasX - x);
          y += K * (dvlMeasY - y);
          P = (1 - K) * P;
        }

        if (useLBL && i % 30 === 0) { // LBL update every 30 seconds
          const lblMeasX = trueX + (Math.random() - 0.5) * 2.0;
          const lblMeasY = trueY + (Math.random() - 0.5) * 2.0;
          const K = P / (P + R); // Kalman gain
          innovation = Math.sqrt(Math.pow(lblMeasX - x, 2) + Math.pow(lblMeasY - y, 2));
          x += K * (lblMeasX - x);
          y += K * (lblMeasY - y);
          P = (1 - K) * P;
        }

        ekfTrajectory.push([x, y]);

        // Calculate errors and uncertainties
        const error = Math.sqrt(Math.pow(trueX - x, 2) + Math.pow(trueY - y, 2));
        positionErrorM.push(error);
        positionUncertainty3Sigma.push(3 * Math.sqrt(P));
        innovations.push(innovation);
        covarianceTrace.push(P);
      }

      // Calculate statistics
      const finalError = positionErrorM[positionErrorM.length - 1];
      const rmsError = Math.sqrt(positionErrorM.reduce((sum, e) => sum + Math.pow(e, 2), 0) / numSteps);
      const maxError = Math.max(...positionErrorM);

      setSimulationData({
        time_s: timeS,
        true_trajectory: trueTrajectory,
        ekf_trajectory: ekfTrajectory,
        position_error_m: positionErrorM,
        position_uncertainty_3sigma: positionUncertainty3Sigma,
        innovations: innovations,
        covariance_trace: covarianceTrace,
        final_position_error_m: finalError,
        rms_position_error_m: rmsError,
        max_position_error_m: maxError,
        sensors_used: {
          ins: true,
          dvl: useDVL,
          lbl: useLBL,
        },
      });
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
                    <span>{(simulationData?.final_position_error_m ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">RMS Error:</span>
                    <span>{(simulationData?.rms_position_error_m ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Max Error:</span>
                    <span>{(simulationData?.max_position_error_m ?? 0).toFixed(2)}m</span>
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
