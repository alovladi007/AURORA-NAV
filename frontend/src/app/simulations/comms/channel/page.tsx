'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';

export default function ChannelModelPage() {
  const [range, setRange] = useState(1000);
  const [frequency, setFrequency] = useState(25);
  const [depth, setDepth] = useState(50);
  const [numPaths, setNumPaths] = useState(5);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSimulation = async () => {
    setIsLoading(true);
    setError(null);
    try {
      // Call the backend channel characteristics API with correct parameters
      const response = await apiPost(SIMULATION_API.CHANNEL, {
        range_m: range,
        frequency_khz: frequency,
        depth_m: depth,
        delay_spread_ms: 10.0,  // Default delay spread
        wind_speed_ms: 5.0,     // Default wind speed
        shipping_level: 0.5,    // Medium shipping
      });

      // Parse backend response - it returns different structure
      // Generate multipath data based on channel characteristics
      const delaySpread = response.delay_spread_ms / 1000 || 0.01; // Convert to seconds
      const pathLoss = response.transmission_loss_db || 60;
      const coherenceBw = response.coherence_bandwidth_hz || 1000;

      // Generate synthetic multipath arrivals based on delay spread
      const paths = Array.from({ length: numPaths }, (_, i) => ({
        delay: delaySpread * (i / numPaths),
        amplitude: Math.exp(-i * 0.5) * Math.exp(-pathLoss / 40),
        phase: Math.random() * 2 * Math.PI,
        doppler: (Math.random() - 0.5) * 2,
      }));

      // Generate impulse response
      const numSamples = 200;
      const maxDelay = delaySpread * 1.5;
      const impulseTime = Array.from({ length: numSamples }, (_, i) => (i / numSamples) * maxDelay);
      const impulseResponse = impulseTime.map((t) => {
        let h = 0;
        paths.forEach((p) => {
          h += p.amplitude * Math.exp(-((t - p.delay) ** 2) / (2 * (delaySpread / 10) ** 2));
        });
        return h;
      });

      // Generate frequency response
      const freqPoints = 100;
      const bandwidth = frequency * 0.2; // 20% bandwidth around carrier
      const freqRange = Array.from({ length: freqPoints }, (_, i) =>
        frequency - bandwidth / 2 + (i / freqPoints) * bandwidth
      );
      const freqResponse = freqRange.map((f) => {
        // Frequency selective fading based on coherence bandwidth
        const selectivity = Math.sin(2 * Math.PI * (f - frequency) / coherenceBw) * 0.3;
        return Math.exp(-pathLoss / 20) * (1 + selectivity);
      });

      setSimulationData({
        paths,
        impulse: {
          time: impulseTime,
          response: impulseResponse
        },
        frequency: {
          range: freqRange,
          response: freqResponse
        },
        metrics: {
          coherenceBW: coherenceBw,
          avgPathLoss: pathLoss,
          delaySpread: delaySpread,
          avgDoppler: response.doppler_spread_hz || 1.0,
          numPaths: paths.length,
        },
      });
    } catch (err) {
      console.error('Error running simulation:', err);
      setError(err instanceof Error ? err.message : 'Failed to run channel model simulation');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Underwater Acoustic Channel Model</h1>
        <p className="text-muted-foreground">
          Simulate multipath underwater acoustic channel with delay spread, Doppler, and frequency-selective fading.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set channel parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="range">Range (m)</Label>
              <Input
                id="range"
                type="number"
                value={range}
                onChange={(e) => setRange(parseInt(e.target.value))}
                min={100}
                max={10000}
              />
            </div>

            <div className="space-y-2">
              <Label>Carrier Frequency (kHz): {frequency}</Label>
              <Slider
                value={[frequency]}
                onValueChange={(value) => setFrequency(value[0])}
                min={10}
                max={100}
                step={5}
              />
            </div>

            <div className="space-y-2">
              <Label>Depth (m): {depth}</Label>
              <Slider
                value={[depth]}
                onValueChange={(value) => setDepth(value[0])}
                min={10}
                max={200}
                step={10}
              />
            </div>

            <div className="space-y-2">
              <Label>Number of Paths: {numPaths}</Label>
              <Slider
                value={[numPaths]}
                onValueChange={(value) => setNumPaths(value[0])}
                min={1}
                max={15}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Generate Channel Model'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Channel Metrics</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Coherence BW:</span>
                    <span>{(simulationData?.metrics?.coherenceBW ?? 0).toFixed(0)} Hz</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Delay Spread:</span>
                    <span>{(simulationData.metrics.delaySpread * 1000).toFixed(2)} ms</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Path Loss:</span>
                    <span>{(simulationData?.metrics?.avgPathLoss ?? 0).toFixed(1)} dB</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Avg Doppler:</span>
                    <span>{(simulationData?.metrics?.avgDoppler ?? 0).toFixed(2)} Hz</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Channel Type:</span>
                    <Badge variant={simulationData.metrics.delaySpread > 0.01 ? 'secondary' : 'default'}>
                      {simulationData.metrics.delaySpread > 0.01 ? 'Freq-Selective' : 'Flat'}
                    </Badge>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {error ? (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-red-700">
                  <p className="font-semibold">Error running simulation</p>
                  <p className="text-sm mt-2">{error}</p>
                  <Button onClick={runSimulation} className="mt-4">Try Again</Button>
                </div>
              </CardContent>
            </Card>
          ) : simulationData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Channel Impulse Response</CardTitle>
                  <CardDescription>Multipath arrivals over time</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.impulse.time.map((t: number) => t * 1000),
                        y: simulationData.impulse.response,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Impulse Response',
                        line: { color: '#3b82f6', width: 1.5 },
                      },
                      {
                        x: simulationData.paths.map((p: any) => p.delay * 1000),
                        y: simulationData.paths.map((p: any) => p.amplitude),
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Path Arrivals',
                        marker: { size: 10, color: '#ef4444', symbol: 'diamond' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (ms)' },
                      yaxis: { title: 'Amplitude' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '350px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Frequency Response</CardTitle>
                  <CardDescription>Frequency-selective fading characteristics</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.frequency.range,
                        y: simulationData.frequency.response.map((r: number) => 20 * Math.log10(r)),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Frequency Response',
                        line: { color: '#10b981', width: 2 },
                        fill: 'tozeroy',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Frequency (kHz)' },
                      yaxis: { title: 'Magnitude (dB)' },
                      showlegend: false,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '350px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Multipath Components</CardTitle>
                  <CardDescription>Individual path characteristics</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b">
                          <th className="text-left p-2">Path #</th>
                          <th className="text-right p-2">Delay (ms)</th>
                          <th className="text-right p-2">Amplitude</th>
                          <th className="text-right p-2">Doppler (Hz)</th>
                          <th className="text-right p-2">Phase (rad)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {simulationData.paths.map((path: any, idx: number) => (
                          <tr key={idx} className="border-b">
                            <td className="p-2">{idx + 1}</td>
                            <td className="text-right p-2">{(path.delay * 1000).toFixed(3)}</td>
                            <td className="text-right p-2">{path.amplitude.toFixed(4)}</td>
                            <td className="text-right p-2">{path.doppler.toFixed(3)}</td>
                            <td className="text-right p-2">{path.phase.toFixed(3)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and generate channel model to see results</p>
                  <p className="text-sm mt-2">
                    Models multipath propagation, delay spread, and frequency-selective fading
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
