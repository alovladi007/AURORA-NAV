'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';

// Dynamic import for Plotly to avoid SSR issues
const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function TANPage() {
  const [terrainResolution, setTerrainResolution] = useState(10);
  const [altimeterNoise, setAltimeterNoise] = useState(0.5);
  const [missionDuration, setMissionDuration] = useState(600);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      // Generate synthetic terrain data
      const gridSize = 50;
      const terrainX = Array.from({ length: gridSize }, (_, i) => i * terrainResolution);
      const terrainY = Array.from({ length: gridSize }, (_, i) => i * terrainResolution);
      const terrainZ = terrainX.map((x) =>
        terrainY.map((y) => {
          // Generate realistic underwater terrain
          const baseDepth = -50;
          const ridge = 20 * Math.sin(x / 50) * Math.cos(y / 50);
          const roughness = 5 * Math.sin(x / 10) * Math.cos(y / 15);
          return baseDepth + ridge + roughness;
        })
      );

      // Generate vehicle trajectory
      const numSteps = Math.floor(missionDuration / 10);
      const trajectoryX = Array.from({ length: numSteps }, (_, i) => 100 + i * 5);
      const trajectoryY = Array.from({ length: numSteps }, (_, i) => 100 + 50 * Math.sin(i / 10));
      const trajectoryZ = trajectoryX.map((x, i) => {
        const y = trajectoryY[i];
        const terrainIdx = Math.floor(x / terrainResolution);
        const terrainIdy = Math.floor(y / terrainResolution);
        if (terrainIdx < gridSize && terrainIdy < gridSize) {
          return terrainZ[terrainIdx][terrainIdy] - 10; // 10m above terrain
        }
        return -40;
      });

      // INS drift simulation
      const insX = trajectoryX.map((x, i) => x + i * 0.5 + Math.random() * 2);
      const insY = trajectoryY.map((y, i) => y + i * 0.3 + Math.random() * 2);

      // TAN correction
      const tanX = trajectoryX.map((x, i) => x + Math.random() * altimeterNoise);
      const tanY = trajectoryY.map((y, i) => y + Math.random() * altimeterNoise);

      // Calculate errors
      const insError = insX.map((x, i) =>
        Math.sqrt(Math.pow(x - trajectoryX[i], 2) + Math.pow(insY[i] - trajectoryY[i], 2))
      );
      const tanError = tanX.map((x, i) =>
        Math.sqrt(Math.pow(x - trajectoryX[i], 2) + Math.pow(tanY[i] - trajectoryY[i], 2))
      );

      setSimulationData({
        terrain: { x: terrainX, y: terrainY, z: terrainZ },
        trajectory: { x: trajectoryX, y: trajectoryY, z: trajectoryZ },
        ins: { x: insX, y: insY },
        tan: { x: tanX, y: tanY },
        errors: { ins: insError, tan: tanError },
        finalINSError: insError[insError.length - 1],
        finalTANError: tanError[tanError.length - 1],
        improvement: insError[insError.length - 1] / tanError[tanError.length - 1],
      });
    } catch (error) {
      console.error('Error running simulation:', error);
      alert('Error running TAN simulation.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Terrain-Aided Navigation (TAN)</h1>
        <p className="text-muted-foreground">
          Simulate terrain-aided navigation for position correction using bathymetric data and altimeter measurements.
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
              <Label>Terrain Resolution (m): {terrainResolution}</Label>
              <Slider
                value={[terrainResolution]}
                onValueChange={(value) => setTerrainResolution(value[0])}
                min={5}
                max={50}
                step={5}
              />
            </div>

            <div className="space-y-2">
              <Label>Altimeter Noise (m): {altimeterNoise.toFixed(2)}</Label>
              <Slider
                value={[altimeterNoise * 10]}
                onValueChange={(value) => setAltimeterNoise(value[0] / 10)}
                min={1}
                max={20}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run TAN Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final INS Error:</span>
                    <span className="text-red-600">{simulationData.finalINSError.toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Final TAN Error:</span>
                    <span className="text-green-600">{simulationData.finalTANError.toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Improvement:</span>
                    <Badge variant="default">{simulationData.improvement.toFixed(1)}x</Badge>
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
                  <CardTitle>3D Terrain and Trajectory</CardTitle>
                  <CardDescription>Vehicle path over bathymetric terrain</CardDescription>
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
                        xaxis: { title: 'X (m)' },
                        yaxis: { title: 'Y (m)' },
                        zaxis: { title: 'Depth (m)' },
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
                        x: Array.from({ length: simulationData.errors.ins.length }, (_, i) => i * 10),
                        y: simulationData.errors.ins,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'INS-Only Error',
                        line: { color: '#ef4444', width: 2 },
                      },
                      {
                        x: Array.from({ length: simulationData.errors.tan.length }, (_, i) => i * 10),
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
                      xaxis: { title: 'X (m)' },
                      yaxis: { title: 'Y (m)', scaleanchor: 'x' },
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
                    TAN uses bathymetric maps and altimeter measurements to constrain navigation drift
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
