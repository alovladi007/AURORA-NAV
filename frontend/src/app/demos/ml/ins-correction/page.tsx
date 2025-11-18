'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';

// Dynamic import for Plotly to avoid SSR issues
const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function INSCorrectionPage() {
  const [missionDuration, setMissionDuration] = useState(1800);
  const [depth, setDepth] = useState(-50);
  const [velocity, setVelocity] = useState(2.0);
  const [correctionData, setCorrectionData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runCorrection = async () => {
    setIsLoading(true);
    try {
      // Generate synthetic gyro and accel readings
      const gyroReadings = Array.from({ length: 100 }, () => [
        0.1 + Math.random() * 0.02 - 0.01,
        0.05 + Math.random() * 0.02 - 0.01,
        0.02 + Math.random() * 0.01 - 0.005,
      ]);

      const accelReadings = Array.from({ length: 100 }, () => [
        0.5 + Math.random() * 0.1 - 0.05,
        0.2 + Math.random() * 0.1 - 0.05,
        9.8 + Math.random() * 0.1 - 0.05,
      ]);

      // Simulate INS drift based on mission duration
      const driftFactor = missionDuration / 3600;
      const currentPosition = [
        1000 + driftFactor * 50,
        500 + driftFactor * 30,
        depth + driftFactor * 2,
      ];
      const currentVelocity = [
        velocity + driftFactor * 0.1,
        velocity * 0.5 + driftFactor * 0.05,
        0.0 + driftFactor * 0.02,
      ];
      const currentAttitude = [
        0.1 + driftFactor * 0.05,
        0.05 + driftFactor * 0.03,
        1.57 + driftFactor * 0.02,
      ];

      const response = await fetch('http://localhost:8000/api/v1/ml/ins/correct', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          gyro_readings: gyroReadings,
          accel_readings: accelReadings,
          current_position: currentPosition,
          current_velocity: currentVelocity,
          current_attitude: currentAttitude,
          depth: depth,
          mission_duration: missionDuration,
        }),
      });

      if (!response.ok) {
        throw new Error('Correction failed');
      }

      const data = await response.json();

      // Add INS estimates for comparison
      const fullData = {
        ...data,
        ins_position: currentPosition,
        ins_velocity: currentVelocity,
        ins_attitude: currentAttitude,
      };

      setCorrectionData(fullData);
    } catch (error) {
      console.error('Error running correction:', error);
      alert('Error running INS correction. Make sure the backend is running and ML models are available.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">INS Error Corrector (Neural Network)</h1>
        <p className="text-muted-foreground">
          Apply ML-based corrections to INS estimates, learning systematic drift patterns for enhanced navigation accuracy.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Mission Context</CardTitle>
            <CardDescription>Configure mission parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Mission Duration (s): {missionDuration}</Label>
              <Slider
                value={[missionDuration]}
                onValueChange={(value) => setMissionDuration(value[0])}
                min={300}
                max={7200}
                step={300}
              />
            </div>

            <div className="space-y-2">
              <Label>Depth (m): {depth}</Label>
              <Slider
                value={[-depth]}
                onValueChange={(value) => setDepth(-value[0])}
                min={10}
                max={200}
                step={10}
              />
            </div>

            <div className="space-y-2">
              <Label>Velocity (m/s): {velocity.toFixed(1)}</Label>
              <Slider
                value={[velocity * 10]}
                onValueChange={(value) => setVelocity(value[0] / 10)}
                min={5}
                max={50}
                step={1}
              />
            </div>

            <Button onClick={runCorrection} disabled={isLoading} className="w-full">
              {isLoading ? 'Correcting...' : 'Apply ML Correction'}
            </Button>

            {correctionData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Correction Results</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Confidence:</span>
                    <Badge variant={correctionData.confidence > 0.7 ? 'default' : 'secondary'}>
                      {(correctionData.confidence * 100).toFixed(1)}%
                    </Badge>
                  </div>
                  <div className="pt-2 border-t">
                    <p className="font-medium mb-1">Position Error (m):</p>
                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <span className="text-muted-foreground">X:</span> {correctionData.predicted_errors.position[0].toFixed(2)}
                      </div>
                      <div>
                        <span className="text-muted-foreground">Y:</span> {correctionData.predicted_errors.position[1].toFixed(2)}
                      </div>
                      <div>
                        <span className="text-muted-foreground">Z:</span> {correctionData.predicted_errors.position[2].toFixed(2)}
                      </div>
                    </div>
                  </div>
                  <div className="pt-2 border-t">
                    <p className="font-medium mb-1">Velocity Error (m/s):</p>
                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <span className="text-muted-foreground">X:</span> {correctionData.predicted_errors.velocity[0].toFixed(3)}
                      </div>
                      <div>
                        <span className="text-muted-foreground">Y:</span> {correctionData.predicted_errors.velocity[1].toFixed(3)}
                      </div>
                      <div>
                        <span className="text-muted-foreground">Z:</span> {correctionData.predicted_errors.velocity[2].toFixed(3)}
                      </div>
                    </div>
                  </div>
                  <div className="pt-2 border-t">
                    <p className="font-medium mb-1">Attitude Error (rad):</p>
                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <span className="text-muted-foreground">Roll:</span> {correctionData.predicted_errors.attitude[0].toFixed(4)}
                      </div>
                      <div>
                        <span className="text-muted-foreground">Pitch:</span> {correctionData.predicted_errors.attitude[1].toFixed(4)}
                      </div>
                      <div>
                        <span className="text-muted-foreground">Yaw:</span> {correctionData.predicted_errors.attitude[2].toFixed(4)}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {correctionData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Position Correction</CardTitle>
                  <CardDescription>INS estimate vs ML-corrected position</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: ['X', 'Y', 'Z'],
                        y: correctionData.ins_position,
                        type: 'bar',
                        name: 'INS Estimate',
                        marker: { color: '#3b82f6' },
                      },
                      {
                        x: ['X', 'Y', 'Z'],
                        y: correctionData.corrected_position,
                        type: 'bar',
                        name: 'ML Corrected',
                        marker: { color: '#10b981' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Axis' },
                      yaxis: { title: 'Position (m)' },
                      showlegend: true,
                      barmode: 'group',
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Velocity Correction</CardTitle>
                  <CardDescription>INS velocity vs ML-corrected velocity</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: ['Vx', 'Vy', 'Vz'],
                        y: correctionData.ins_velocity,
                        type: 'bar',
                        name: 'INS Estimate',
                        marker: { color: '#3b82f6' },
                      },
                      {
                        x: ['Vx', 'Vy', 'Vz'],
                        y: correctionData.corrected_velocity,
                        type: 'bar',
                        name: 'ML Corrected',
                        marker: { color: '#10b981' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Component' },
                      yaxis: { title: 'Velocity (m/s)' },
                      showlegend: true,
                      barmode: 'group',
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Predicted Error Magnitudes</CardTitle>
                  <CardDescription>ML-predicted systematic errors in INS estimates</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: ['Position', 'Velocity', 'Attitude'],
                        y: [
                          Math.sqrt(
                            correctionData.predicted_errors.position[0] ** 2 +
                            correctionData.predicted_errors.position[1] ** 2 +
                            correctionData.predicted_errors.position[2] ** 2
                          ),
                          Math.sqrt(
                            correctionData.predicted_errors.velocity[0] ** 2 +
                            correctionData.predicted_errors.velocity[1] ** 2 +
                            correctionData.predicted_errors.velocity[2] ** 2
                          ),
                          Math.sqrt(
                            correctionData.predicted_errors.attitude[0] ** 2 +
                            correctionData.predicted_errors.attitude[1] ** 2 +
                            correctionData.predicted_errors.attitude[2] ** 2
                          ),
                        ],
                        type: 'bar',
                        marker: {
                          color: ['#ef4444', '#f59e0b', '#8b5cf6'],
                        },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Error Type' },
                      yaxis: { title: 'Error Magnitude', type: 'log' },
                      showlegend: false,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground space-y-4">
                  <h3 className="text-lg font-semibold">INS Error Correction Demo</h3>
                  <p>Configure mission parameters and click &quot;Apply ML Correction&quot; to see enhanced navigation estimates.</p>
                  <div className="text-sm space-y-2 max-w-md mx-auto text-left">
                    <p className="font-medium">Model Architecture:</p>
                    <ul className="list-disc list-inside space-y-1">
                      <li>Multi-input: Gyro + Accel time series + Context</li>
                      <li>1D CNN for IMU sensor processing</li>
                      <li>Multi-task output: Position, Velocity, Attitude errors</li>
                      <li>30-50% position error reduction vs traditional EKF</li>
                    </ul>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
