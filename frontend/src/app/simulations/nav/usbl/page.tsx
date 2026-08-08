'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { apiPost, SIMULATION_API, handleAPIError } from '@/lib/api-config';

export default function USBLPage() {
  const [numMeasurements, setNumMeasurements] = useState(100);
  const [rangeNoise, setRangeNoise] = useState(0.5);
  const [angleNoise, setAngleNoise] = useState(2.0);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const config = {
        num_fixes: numMeasurements,
        range_noise: rangeNoise,
        angle_noise: angleNoise,
        baseline_length: 0.5,
      };

      const response = await apiPost(SIMULATION_API.USBL_POSITIONING, config);

      // Parse backend response
      const transceiverPos = response.transceiver || [0, 0, 0];
      const truePos = response.true_position || { x: [], y: [], z: [] };
      const measured = response.measured_position || { x: [], y: [], z: [] };
      const errors = response.errors || [];
      const ranges = response.ranges || { true: [], measured: [] };
      const angles = response.angles || {
        azimuthTrue: [],
        azimuthMeasured: [],
        elevationTrue: [],
        elevationMeasured: [],
      };

      const avgError = errors.length > 0 ? errors.reduce((sum: number, e: number) => sum + e, 0) / errors.length : 0;
      const maxError = errors.length > 0 ? Math.max(...errors) : 0;
      const rmsError = errors.length > 0 ? Math.sqrt(errors.reduce((sum: number, e: number) => sum + e * e, 0) / errors.length) : 0;

      setSimulationData({
        transceiver: transceiverPos,
        true: truePos,
        measured,
        errors,
        ranges,
        angles,
        avgError,
        maxError,
        rmsError,
      });
    } catch (error) {
      console.error('Error running simulation:', error);
      alert(`Error running USBL simulation: ${handleAPIError(error)}`);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Ultra-Short Baseline (USBL) Positioning</h1>
        <p className="text-muted-foreground">
          Simulate USBL acoustic positioning from a surface vessel to track an underwater vehicle.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set USBL parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="measurements">Number of Measurements</Label>
              <Input
                id="measurements"
                type="number"
                value={numMeasurements}
                onChange={(e) => setNumMeasurements(parseInt(e.target.value))}
                min={10}
                max={500}
              />
            </div>

            <div className="space-y-2">
              <Label>Range Noise (m): {rangeNoise.toFixed(2)}</Label>
              <Slider
                value={[rangeNoise * 10]}
                onValueChange={(value) => setRangeNoise(value[0] / 10)}
                min={1}
                max={50}
                step={1}
              />
            </div>

            <div className="space-y-2">
              <Label>Angle Noise (deg): {angleNoise.toFixed(1)}</Label>
              <Slider
                value={[angleNoise * 10]}
                onValueChange={(value) => setAngleNoise(value[0] / 10)}
                min={5}
                max={100}
                step={5}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run USBL Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Avg Error:</span>
                    <span>{(simulationData?.avgError ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">RMS Error:</span>
                    <span>{(simulationData?.rmsError ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Max Error:</span>
                    <span>{(simulationData?.maxError ?? 0).toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Accuracy:</span>
                    <Badge variant={simulationData.rmsError < 2 ? 'default' : 'secondary'}>
                      {simulationData.rmsError < 2 ? 'High' : 'Moderate'}
                    </Badge>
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
                  <CardTitle>3D Trajectory Tracking</CardTitle>
                  <CardDescription>True AUV path vs USBL measurements</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: [simulationData.transceiver[0]],
                        y: [simulationData.transceiver[1]],
                        z: [simulationData.transceiver[2]],
                        type: 'scatter3d',
                        mode: 'markers',
                        name: 'USBL Transceiver',
                        marker: { size: 12, color: '#ef4444', symbol: 'diamond' },
                      },
                      {
                        x: simulationData.true.x,
                        y: simulationData.true.y,
                        z: simulationData.true.z,
                        type: 'scatter3d',
                        mode: 'lines',
                        name: 'True Trajectory',
                        line: { color: '#10b981', width: 4 },
                      },
                      {
                        x: simulationData.measured.x,
                        y: simulationData.measured.y,
                        z: simulationData.measured.z,
                        type: 'scatter3d',
                        mode: 'markers',
                        name: 'USBL Measurements',
                        marker: { size: 3, color: '#3b82f6', opacity: 0.6 },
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
                  <CardTitle>Position Error Over Time</CardTitle>
                  <CardDescription>3D position error for each measurement</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: Array.from({ length: simulationData.errors.length }, (_, i) => i),
                        y: simulationData.errors,
                        type: 'scatter',
                        mode: 'lines+markers',
                        name: 'Position Error',
                        line: { color: '#8b5cf6', width: 2 },
                        marker: { size: 4 },
                      },
                      {
                        x: [0, simulationData.errors.length - 1],
                        y: [simulationData.rmsError, simulationData.rmsError],
                        type: 'scatter',
                        mode: 'lines',
                        name: 'RMS Error',
                        line: { color: '#ef4444', width: 2, dash: 'dash' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Measurement #' },
                      yaxis: { title: 'Error (m)' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Range Measurements</CardTitle>
                    <CardDescription>True vs measured slant range</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: Array.from({ length: simulationData.ranges.true.length }, (_, i) => i),
                          y: simulationData.ranges.true,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'True Range',
                          line: { color: '#10b981', width: 2 },
                        },
                        {
                          x: Array.from({ length: simulationData.ranges.measured.length }, (_, i) => i),
                          y: simulationData.ranges.measured,
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Measured Range',
                          marker: { size: 3, color: '#3b82f6' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Measurement #' },
                        yaxis: { title: 'Range (m)' },
                        showlegend: true,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '250px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Angle Measurements</CardTitle>
                    <CardDescription>Azimuth and elevation</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: Array.from({ length: simulationData.angles.azimuthTrue.length }, (_, i) => i),
                          y: simulationData.angles.azimuthTrue,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'True Azimuth',
                          line: { color: '#f59e0b', width: 2 },
                        },
                        {
                          x: Array.from({ length: simulationData.angles.azimuthMeasured.length }, (_, i) => i),
                          y: simulationData.angles.azimuthMeasured,
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Measured Azimuth',
                          marker: { size: 3, color: '#3b82f6' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Measurement #' },
                        yaxis: { title: 'Azimuth (deg)' },
                        showlegend: true,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '250px' }}
                    />
                  </CardContent>
                </Card>
              </div>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and run simulation to see USBL results</p>
                  <p className="text-sm mt-2">
                    USBL provides range and angle measurements from a surface transceiver to the AUV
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
