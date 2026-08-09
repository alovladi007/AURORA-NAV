'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';

export default function SpectrumPage() {
  const [centerFreq, setCenterFreq] = useState(25);
  const [bandwidth, setBandwidth] = useState(10);
  const [numUsers, setNumUsers] = useState(3);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSimulation = async () => {
    setIsLoading(true);
    setError(null);
    try {
      // Call the backend spectrum sensing API
      const response = await apiPost(SIMULATION_API.SPECTRUM_SENSE, {
        center_frequency: centerFreq,
        bandwidth: bandwidth,
        num_users: numUsers,
        noise_floor: -80,
        detection_threshold: -60,
      });

      // Map the real energy-detection response. detected_bands entries are
      // [frequency_hz, power_db] pairs; noise floor is a scalar level.
      const ed = response.energy_detection ?? {};
      const freqsHz: number[] = ed.frequencies_hz ?? [];
      const powerDb: number[] = ed.power_spectrum_db ?? [];
      const noiseFloorDb: number = ed.noise_floor_db ?? -80;
      const thresholdDb: number = ed.threshold_db ?? noiseFloorDb + 10;
      const bands: any[] = ed.detected_bands ?? [];
      const freeChannels: any[] = response.free_channels ?? [];
      const summary = response.summary ?? {};

      const occupancy = freqsHz.length
        ? ((ed.num_occupied_bands ?? bands.length) / Math.max(freqsHz.length, 1)) * 100
        : 0;

      setSimulationData({
        freqAxis: freqsHz.map((f: number) => f / 1000),
        noise: powerDb.map(() => noiseFloorDb),
        spectrum: powerDb,
        users: bands.slice(0, 12).map((b: any, i: number) => ({
          id: i + 1,
          frequency: (Array.isArray(b) ? b[0] : b.frequency_hz ?? 0) / 1000,
          bandwidth: (freqsHz[1] ?? 100) / 1000,
          power: Array.isArray(b) ? b[1] : b.power_db ?? noiseFloorDb,
        })),
        availableChannels: freeChannels.slice(0, 10).map((c: any, i: number) => ({
          frequency: (Array.isArray(c) ? c[0] : c.frequency_hz ?? c.frequency ?? 0) / 1000,
          bandwidth: (Array.isArray(c) ? c[1] ?? 100 : c.bandwidth_hz ?? 100) / 1000,
          power: noiseFloorDb,
        })),
        metrics: {
          centerFreq,
          bandwidth,
          numUsers,
          occupancy,
          interference: summary.cyclostationary_signal_detected ? 'High' : 'Low',
          availableChannels: summary.num_free_channels ?? freeChannels.length,
          qualityChannels: freeChannels.length,
          thresholdDb,
        },
      });
    } catch (err) {
      console.error('Error:', err);
      setError(err instanceof Error ? err.message : 'Failed to run spectrum sensing');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Spectrum Sensing and Management</h1>
        <p className="text-muted-foreground">
          Detect spectrum occupancy, identify interferers, and find available channels for dynamic spectrum access.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set spectrum parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Center Frequency (kHz): {centerFreq}</Label>
              <Slider
                value={[centerFreq]}
                onValueChange={(v) => setCenterFreq(v[0])}
                min={10}
                max={40}
                step={5}
              />
            </div>

            <div className="space-y-2">
              <Label>Bandwidth (kHz): {bandwidth}</Label>
              <Slider
                value={[bandwidth]}
                onValueChange={(v) => setBandwidth(v[0])}
                min={5}
                max={20}
                step={1}
              />
            </div>

            <div className="space-y-2">
              <Label>Number of Users: {numUsers}</Label>
              <Slider
                value={[numUsers]}
                onValueChange={(v) => setNumUsers(v[0])}
                min={1}
                max={8}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Sense Spectrum'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Spectrum Analysis</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Occupancy:</span>
                    <Badge variant={simulationData.metrics.occupancy > 70 ? 'destructive' : 'default'}>
                      {(simulationData?.metrics?.occupancy ?? 0).toFixed(0)}%
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Interference:</span>
                    <Badge variant={simulationData.metrics.interference === 'High' ? 'secondary' : 'default'}>
                      {simulationData.metrics.interference}
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Available Channels:</span>
                    <span className="text-emerald-700">{simulationData.metrics.availableChannels}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Quality Channels:</span>
                    <span>{simulationData.metrics.qualityChannels}</span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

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
                  <CardTitle>Power Spectral Density</CardTitle>
                  <CardDescription>Frequency spectrum showing active users and interference</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.freqAxis,
                        y: simulationData.noise,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Noise Floor',
                        line: { color: '#d1d5db', width: 1 },
                      },
                      {
                        x: simulationData.freqAxis,
                        y: simulationData.spectrum,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Measured PSD',
                        line: { color: '#3b82f6', width: 2 },
                        fill: 'tozeroy',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Frequency (kHz)' },
                      yaxis: { title: 'Power (dBm/Hz)' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '350px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Detected Users</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="space-y-2">
                      {simulationData.users.map((user: any) => (
                        <div key={user.id} className="flex items-center justify-between p-2 border rounded text-sm">
                          <div>
                            <div className="font-semibold">User {user.id}</div>
                            <div className="text-xs text-muted-foreground">
                              {user.frequency.toFixed(1)} kHz ± {(user.bandwidth / 2).toFixed(1)} kHz
                            </div>
                          </div>
                          <div className="text-right">
                            <div className="text-xs text-muted-foreground">Power</div>
                            <div className="font-mono">{user.power.toFixed(1)} dBm</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Available Channels</CardTitle>
                    <CardDescription>Top 5 clean channels</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="space-y-2">
                      {simulationData.availableChannels.slice(0, 5).map((channel: any, idx: number) => (
                        <div key={idx} className="flex items-center justify-between p-2 border rounded text-sm">
                          <div>
                            <div className="font-semibold">Channel {idx + 1}</div>
                            <div className="text-xs text-muted-foreground">
                              {channel.frequency.toFixed(1)} kHz
                            </div>
                          </div>
                          <div className="text-right">
                            <Badge variant={channel.power < -70 ? 'default' : 'secondary'}>
                              {channel.power.toFixed(0)} dBm
                            </Badge>
                          </div>
                        </div>
                      ))}
                      {simulationData.availableChannels.length === 0 && (
                        <div className="text-center text-muted-foreground p-4">
                          No available channels found
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Cognitive Radio Applications</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-2 gap-4 text-sm">
                    <div className="space-y-2">
                      <div className="font-semibold">Dynamic Spectrum Access</div>
                      <ul className="list-disc list-inside space-y-1 text-muted-foreground">
                        <li>Detect idle frequency bands</li>
                        <li>Opportunistic channel usage</li>
                        <li>Avoid primary user interference</li>
                        <li>Maximize spectral efficiency</li>
                      </ul>
                    </div>
                    <div className="space-y-2">
                      <div className="font-semibold">Interference Mitigation</div>
                      <ul className="list-disc list-inside space-y-1 text-muted-foreground">
                        <li>Identify interfering sources</li>
                        <li>Frequency-agile transmission</li>
                        <li>Adaptive power control</li>
                        <li>Coordination with other users</li>
                      </ul>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and sense spectrum</p>
                  <p className="text-sm mt-2">
                    Spectrum sensing enables cognitive radios to find and utilize idle frequency bands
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
