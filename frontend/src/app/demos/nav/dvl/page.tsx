'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function DVLAidingPage() {
  const [duration, setDuration] = useState(1800);
  const [dvlNoise, setDvlNoise] = useState(0.005);
  const [altitude, setAltitude] = useState(50);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/simulations/dvl-aiding', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          duration_s: duration,
          dvl_noise_ms: dvlNoise,
          altitude_m: altitude,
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
        <h1 className="text-3xl font-bold">DVL Aiding Comparison</h1>
        <p className="text-muted-foreground">
          Compare INS-only vs. DVL-aided navigation performance
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>DVL parameters</CardDescription>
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
              <Label htmlFor="altitude">Altitude (m)</Label>
              <Input
                id="altitude"
                type="number"
                value={altitude}
                onChange={(e) => setAltitude(parseFloat(e.target.value))}
                min={10}
                max={500}
                step={10}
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
                    <span className="text-muted-foreground">INS-Only Error:</span>
                    <span className="font-medium text-red-600">
                      {simulationData.ins_only_final_error_m.toFixed(2)}m
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">DVL-Aided Error:</span>
                    <span className="font-medium text-green-600">
                      {simulationData.dvl_aided_final_error_m.toFixed(2)}m
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Improvement:</span>
                    <span className="font-medium">
                      {simulationData.improvement_factor.toFixed(1)}x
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
                  <CardDescription>Horizontal drift comparison</CardDescription>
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
                      xaxis: { title: 'X Error (m)' },
                      yaxis: { title: 'Y Error (m)', scaleanchor: 'x' },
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
                  <CardDescription>Velocity measurements over time</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.dvl_velocities.map((v: number[]) =>
                          Math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
                        ),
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
