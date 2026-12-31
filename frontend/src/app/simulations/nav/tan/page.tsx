'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { adaptTan } from '@/lib/sim-adapters';
import Plot from '@/components/PlotlyChart';
import { apiPost, SIMULATION_API, handleAPIError } from '@/lib/api-config';

export default function TANPage() {
  const [terrainResolution, setTerrainResolution] = useState(10);
  const [altimeterNoise, setAltimeterNoise] = useState(0.5);
  const [duration, setDuration] = useState('600');
  const missionDuration = Number(duration);
  const valid = missionDuration >= 200 && missionDuration <= 3600 && missionDuration % 10 === 0;
  const [simulationData, setSimulationData] = useState<ReturnType<typeof adaptTan> | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearResults = () => {
    setSimulationData(null);
    setError(null);
  };

  const runSimulation = async () => {
    if (!valid || isLoading) return;
    clearResults();
    setIsLoading(true);
    try {
      const config = {
        grid_resolution: terrainResolution,
        measurement_noise: altimeterNoise,
        duration: missionDuration,
      };

      const response = await apiPost(SIMULATION_API.TAN_CORRELATION, config);

      setSimulationData(adaptTan(response, missionDuration));
    } catch (cause) {
      setError(handleAPIError(cause));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Terrain-Aided Navigation (TAN)</h1>
        <p className="text-muted-foreground">
          Explore a synthetic seafloor and a simulated depth profile sampled every ten seconds.
          The demo uses seed 42 to repeat the measurement noise.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set TAN simulation parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="duration">Simulation window (s)</Label>
              <Input
                id="duration"
                type="number"
                value={duration}
                onChange={e => { setDuration(e.target.value); clearResults(); }}
                min={200}
                max={3600}
                step={10}
                disabled={isLoading}
              />
              {!valid && <p role="alert">Use 200 to 3,600 seconds in ten-second increments.</p>}
            </div>

            <div className="space-y-2">
              <Label>Nominal terrain spacing (m) · {terrainResolution}</Label>
              <Slider
                value={[terrainResolution]}
                disabled={isLoading}
                onValueChange={value => { setTerrainResolution(value[0]); clearResults(); }}
                min={5}
                max={50}
                step={5}
              />
            </div>

            <div className="space-y-2">
              <Label>Depth noise (m) · {altimeterNoise.toFixed(2)}</Label>
              <Slider
                value={[altimeterNoise * 10]}
                disabled={isLoading}
                onValueChange={value => { setAltimeterNoise(value[0] / 10); clearResults(); }}
                min={1}
                max={20}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={!valid || isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run TAN Simulation'}
            </Button>

            {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final INS Error:</span>
                    <span className="text-red-700">{simulationData.finalINSError.toFixed(2)} m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final TAN Error:</span>
                    <span className="text-emerald-700">{simulationData.finalTANError.toFixed(2)} m</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">TAN RMS error</span>
                    <span>{simulationData.rmsError.toFixed(2)} m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Accepted terrain fixes</span>
                    <span>{simulationData.acceptedFixes}</span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 min-w-0 space-y-4">
          {simulationData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>3D Terrain and Trajectory</CardTitle>
                  <CardDescription>Reference path over the simulated seafloor</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.terrain.x,
                        y: simulationData.terrain.y,
                        z: simulationData.terrain.z,
                        type: 'surface',
                        colorscale: 'Earth',
                        name: 'Terrain',
                        showscale: false,
                        opacity: 0.7,
                      },
                      {
                        x: simulationData.trajectory.x,
                        y: simulationData.trajectory.y,
                        z: simulationData.trajectory.z,
                        type: 'scatter3d',
                        mode: 'lines',
                        name: 'True Trajectory',
                        line: { color: '#10b981', width: 4 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      scene: {
                        xaxis: { title: 'East (m)' },
                        yaxis: { title: 'North (m)' },
                        zaxis: { title: 'Elevation (m)' },
                        camera: {
                          eye: { x: 1.5, y: 1.5, z: 1.3 },
                        },
                      },
                      showlegend: true,
                      margin: { l: 0, r: 0, t: 0, b: 0 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '450px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Horizontal Position Error Over Time</CardTitle>
                  <CardDescription>INS-only vs Terrain-aided navigation</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_s,
                        y: simulationData.errors.ins,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'INS-Only Error',
                        line: { color: '#ef4444', width: 2 },
                      },
                      {
                        x: simulationData.time_s,
                        y: simulationData.errors.tan,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'TAN-Aided Error',
                        line: { color: '#10b981', width: 2 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Horizontal Error (m)' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>2D Trajectory Comparison</CardTitle>
                  <CardDescription>True path vs INS-only vs TAN-corrected</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.trajectory.x,
                        y: simulationData.trajectory.y,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'True Trajectory',
                        line: { color: '#10b981', width: 3 },
                      },
                      {
                        x: simulationData.ins.x,
                        y: simulationData.ins.y,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'INS-Only',
                        line: { color: '#ef4444', width: 2, dash: 'dash' },
                      },
                      {
                        x: simulationData.tan.x,
                        y: simulationData.tan.y,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'TAN-Corrected',
                        line: { color: '#3b82f6', width: 2 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'East (m)' },
                      yaxis: { title: 'North (m)', scaleanchor: 'x' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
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
                  <p>Configure parameters and run simulation to see TAN results</p>
                  <p className="text-sm mt-2">
                    This example generates its own terrain. It uses no surveyed bathymetry.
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
