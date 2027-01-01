'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost, handleAPIError } from '@/lib/api-config';
import { adaptLblPositioning } from '@/lib/sim-adapters';

export default function LBLPositioningPage() {
  const [seed, setSeed] = useState('42');
  const valid = seed !== '' && Number.isSafeInteger(Number(seed)) && Number(seed) >= 0;
  const [simulationData, setSimulationData] = useState<ReturnType<typeof adaptLblPositioning> | null>(null);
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
      const data = await apiPost(SIMULATION_API.LBL_POSITIONING, {
        seed: Number(seed),
      });
      setSimulationData(adaptLblPositioning(data));
    } catch (cause) {
      setError(handleAPIError(cause));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">LBL Acoustic Positioning</h1>
        <p className="text-muted-foreground">
          Long Baseline acoustic positioning with GDOP analysis
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Fixed four-transponder square with 500 m sides</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <p className="text-sm text-muted-foreground">
              The model follows two circular laps at 50 m depth. Transponders sit at 80 m depth.
              Geometry and range noise settings are fixed by this demonstration.
            </p>
            <div className="space-y-2">
              <Label htmlFor="range-seed">Simulation seed</Label>
              <Input id="range-seed" type="number" min={0} step={1} required disabled={isLoading}
                value={seed} onChange={e => { setSeed(e.target.value); clearResults(); }} />
              {!valid && <p role="alert">Enter a nonnegative whole number.</p>}
              <p className="text-sm text-muted-foreground">
                Reuse a seed to repeat the same range noise and initial position guesses.
              </p>
            </div>
            <Button onClick={runSimulation} disabled={!valid || isLoading} className="w-full">
              {isLoading ? 'Running…' : 'Run Simulation'}
            </Button>

            {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <p>{simulationData.estimated_positions.length} valid fixes across {simulationData.true_positions.length} samples</p>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Mean horizontal error</span>
                    <span>{simulationData.average_position_error_m.toFixed(2)} m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Mean GDOP</span>
                    <span>{simulationData.average_gdop?.toFixed(2) ?? 'Unavailable'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Median radial error (CEP)</span>
                    <span>{simulationData.cep_m.toFixed(2)} m</span>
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
                  <CardTitle>Transponder Array & Position Estimates</CardTitle>
                  <CardDescription>2D view of LBL array and position fixes</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.transponder_positions.map((p: number[]) => p[0]),
                        y: simulationData.transponder_positions.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'markers+text',
                        name: 'Transponders',
                        marker: { color: '#ef4444', size: 12, symbol: 'triangle-up' },
                        text: simulationData.transponder_positions.map((_: any, i: number) => `T${i+1}`),
                        textposition: 'top center',
                      },
                      {
                        x: simulationData.estimated_positions.map((p: number[]) => p[0]),
                        y: simulationData.estimated_positions.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Estimated Positions',
                        marker: {
                          color: simulationData.position_errors,
                          colorscale: 'Viridis',
                          showscale: true,
                          colorbar: { title: 'Error (m)' },
                          size: 4,
                        },
                      },
                      {
                        x: simulationData.true_positions.map((p: number[]) => p[0]),
                        y: simulationData.true_positions.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'markers',
                        name: 'True Positions',
                        marker: { color: '#10b981', size: 2, symbol: 'x' },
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
                    style={{ width: '100%', height: '500px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>GDOP Heatmap</CardTitle>
                  <CardDescription>Geometric dilution of precision, capped at 10 for display</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        z: simulationData.gdop_grid,
                        x: simulationData.gdop_x,
                        y: simulationData.gdop_y,
                        type: 'heatmap',
                        colorscale: 'Jet',
                        colorbar: { title: 'GDOP' },
                        zmin: 0,
                        zmax: 10,
                      },
                      {
                        x: simulationData.transponder_positions.map((p: number[]) => p[0]),
                        y: simulationData.transponder_positions.map((p: number[]) => p[1]),
                        type: 'scatter',
                        mode: 'markers+text',
                        name: 'Transponders',
                        marker: { color: '#ffffff', size: 12, symbol: 'triangle-up', line: { color: '#000000', width: 2 } },
                        text: simulationData.transponder_positions.map((_: any, i: number) => `T${i+1}`),
                        textfont: { color: '#ffffff' },
                        textposition: 'top center',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'East (m)' },
                      yaxis: { title: 'North (m)', scaleanchor: 'x' },
                      showlegend: false,
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '500px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Position Error Statistics</CardTitle>
                  <CardDescription>Horizontal errors for valid fixes</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        y: simulationData.position_errors,
                        type: 'box',
                        name: 'Position Error',
                        marker: { color: '#3b82f6' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      yaxis: { title: 'Position Error (m)' },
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
                  <p>Run the fixed-array simulation to see results</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
