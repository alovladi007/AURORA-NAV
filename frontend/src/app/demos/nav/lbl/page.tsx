'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function LBLPositioningPage() {
  const [numTransponders, setNumTransponders] = useState(4);
  const [rangeNoise, setRangeNoise] = useState(0.5);
  const [baselineLength, setBaselineLength] = useState(1000);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/simulations/lbl-positioning', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          num_transponders: numTransponders,
          range_noise_m: rangeNoise,
          baseline_length_m: baselineLength,
          num_positions: 100,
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
        <h1 className="text-3xl font-bold">LBL Acoustic Positioning</h1>
        <p className="text-muted-foreground">
          Long Baseline acoustic positioning with GDOP analysis
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>LBL array setup</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="numTransponders">Number of Transponders</Label>
              <Input
                id="numTransponders"
                type="number"
                value={numTransponders}
                onChange={(e) => setNumTransponders(parseInt(e.target.value))}
                min={3}
                max={10}
              />
            </div>

            <div className="space-y-2">
              <Label>Range Noise (m): {rangeNoise.toFixed(2)}</Label>
              <Slider
                value={[rangeNoise * 10]}
                onValueChange={(value) => setRangeNoise(value[0] / 10)}
                min={0.1}
                max={50}
                step={0.1}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="baseline">Baseline Length (m)</Label>
              <Input
                id="baseline"
                type="number"
                value={baselineLength}
                onChange={(e) => setBaselineLength(parseFloat(e.target.value))}
                min={100}
                max={5000}
                step={100}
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
                    <span className="text-muted-foreground">Avg Position Error:</span>
                    <span>{simulationData.average_position_error_m.toFixed(2)}m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Avg GDOP:</span>
                    <span>{simulationData.average_gdop.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">CEP:</span>
                    <span>{simulationData.cep_m.toFixed(2)}m</span>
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
                      xaxis: { title: 'X (m)' },
                      yaxis: { title: 'Y (m)', scaleanchor: 'x' },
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
                  <CardDescription>Geometric Dilution of Precision across area</CardDescription>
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
                      xaxis: { title: 'X (m)' },
                      yaxis: { title: 'Y (m)', scaleanchor: 'x' },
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
                  <CardDescription>Error distribution across test positions</CardDescription>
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
