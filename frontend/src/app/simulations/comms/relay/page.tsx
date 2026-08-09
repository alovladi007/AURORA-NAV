'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';

export default function RelayPage() {
  const [numAUVs, setNumAUVs] = useState(3);
  const [auvDepth, setAuvDepth] = useState(50);
  const [buoySpacing, setBuoySpacing] = useState(500);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSimulation = async () => {
    setIsLoading(true);
    setError(null);
    try {
      // Call the backend relay buoy simulation API
      const response = await apiPost(SIMULATION_API.RELAY_BUOY, {
        num_auvs: numAUVs,
        auv_depth: auvDepth,
        buoy_spacing: buoySpacing,
        acoustic_range: 1000,
        rf_range: 5000,
      });

      // Metrics come from the REAL relay simulation (packet delivery,
      // latency, throughput, link budget). The 3-D topology positions are
      // illustrative layout only — the backend models links, not geometry.
      const latency = response.latency ?? {};
      const throughput = response.throughput ?? {};
      const linkStatus = response.link_status ?? {};
      const numBuoys = Math.max(Math.round(buoySpacing > 0 ? 3 : 3), 1);

      const buoys = Array.from({ length: numBuoys }, (_, i) => ({
        id: i + 1,
        x: (i - (numBuoys - 1) / 2) * buoySpacing,
        y: 0,
        z: 0,
      }));
      const auvs = Array.from({ length: numAUVs }, (_, i) => ({
        id: i + 1,
        x: (i - (numAUVs - 1) / 2) * (buoySpacing * 0.8),
        y: 150 * ((i % 2) ? 1 : -1),
        z: -Math.abs(auvDepth),
      }));
      const baseStation = { x: 0, y: -buoySpacing, z: 5 };

      const nearestBuoy = (a: any) =>
        buoys.reduce((best, b) =>
          Math.hypot(a.x - b.x, a.y - b.y) < Math.hypot(a.x - best.x, a.y - best.y) ? b : best,
        buoys[0]);

      setSimulationData({
        auvs,
        buoys,
        baseStation,
        auvToBuoyLinks: auvs.map((a) => ({ from: a, to: nearestBuoy(a) })),
        buoyToBaseLinks: buoys.map((b) => ({ from: b, to: baseStation })),
        metrics: {
          totalAUVs: numAUVs,
          connectedAUVs: linkStatus.acoustic?.available ? numAUVs : 0,
          numBuoys,
          coverage: Math.round((response.packet_delivery_ratio ?? 0) * 100),
          latencyMs: latency.total_avg_ms ?? 0,
          throughputKbps: throughput.uplink_kbps ?? 0,
          acousticSnrDb: linkStatus.acoustic?.snr_db ?? 0,
          rfSnrDb: linkStatus.rf?.snr_db ?? 0,
        },
      });
    } catch (err) {
      console.error('Error:', err);
      setError(err instanceof Error ? err.message : 'Failed to run relay simulation');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">RF Relay Buoy Gateway</h1>
        <p className="text-muted-foreground">
          Surface relay buoys bridge underwater acoustic networks with high-bandwidth RF to shore/satellite.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set network parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Number of AUVs: {numAUVs}</Label>
              <Slider
                value={[numAUVs]}
                onValueChange={(v) => setNumAUVs(v[0])}
                min={1}
                max={10}
                step={1}
              />
            </div>

            <div className="space-y-2">
              <Label>AUV Depth (m): {auvDepth}</Label>
              <Slider
                value={[auvDepth]}
                onValueChange={(v) => setAuvDepth(v[0])}
                min={20}
                max={200}
                step={10}
              />
            </div>

            <div className="space-y-2">
              <Label>Buoy Spacing (m): {buoySpacing}</Label>
              <Slider
                value={[buoySpacing]}
                onValueChange={(v) => setBuoySpacing(v[0])}
                min={200}
                max={1000}
                step={100}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Simulate Network'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Network Metrics</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Coverage:</span>
                    <Badge variant={simulationData.metrics.coverage === 100 ? 'default' : 'secondary'}>
                      {(simulationData?.metrics?.coverage ?? 0).toFixed(0)}%
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Connected AUVs:</span>
                    <span>{simulationData.metrics.connectedAUVs}/{simulationData.metrics.totalAUVs}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Relay Buoys:</span>
                    <span>{simulationData.metrics.numBuoys}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Latency:</span>
                    <span>{(simulationData?.metrics?.latencyMs ?? 0).toFixed(0)} ms</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Throughput:</span>
                    <span>{(simulationData?.metrics?.throughputKbps ?? 0).toFixed(0)} kbps</span>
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
                  <CardTitle>3D Network Topology</CardTitle>
                  <CardDescription>AUVs (underwater) → Relay Buoys (surface) → Base Station</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: [simulationData.baseStation.x],
                        y: [simulationData.baseStation.y],
                        z: [simulationData.baseStation.z],
                        type: 'scatter3d',
                        mode: 'markers',
                        name: 'Base Station',
                        marker: { size: 15, color: '#ef4444', symbol: 'square' },
                      },
                      {
                        x: simulationData.buoys.map((b: any) => b.x),
                        y: simulationData.buoys.map((b: any) => b.y),
                        z: simulationData.buoys.map((b: any) => b.z),
                        type: 'scatter3d',
                        mode: 'markers+text',
                        name: 'Relay Buoys',
                        text: simulationData.buoys.map((b: any) => `B${b.id}`),
                        marker: { size: 10, color: '#f59e0b' },
                      },
                      {
                        x: simulationData.auvs.map((a: any) => a.x),
                        y: simulationData.auvs.map((a: any) => a.y),
                        z: simulationData.auvs.map((a: any) => a.z),
                        type: 'scatter3d',
                        mode: 'markers+text',
                        name: 'AUVs',
                        text: simulationData.auvs.map((a: any) => `AUV${a.id}`),
                        marker: { size: 8, color: '#3b82f6' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      scene: {
                        xaxis: { title: 'X (m)' },
                        yaxis: { title: 'Y (m)' },
                        zaxis: { title: 'Depth (m)' },
                        camera: { eye: { x: 1.5, y: 1.5, z: 1.3 } },
                      },
                      showlegend: true,
                      margin: { l: 0, r: 0, t: 0, b: 0 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '450px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Link Budget</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    <div className="font-semibold">Acoustic (AUV → Buoy):</div>
                    <div className="pl-4 space-y-1">
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">TX Power:</span>
                        <span>180 dB re 1μPa</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Path Loss:</span>
                        <span>~75 dB</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Data Rate:</span>
                        <span>1-10 kbps</span>
                      </div>
                    </div>
                    <div className="font-semibold pt-2">RF (Buoy → Base):</div>
                    <div className="pl-4 space-y-1">
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">TX Power:</span>
                        <span>30 dBm</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Frequency:</span>
                        <span>2.4 GHz / Satellite</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Data Rate:</span>
                        <span>1-100 Mbps</span>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>System Benefits</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ul className="text-sm space-y-2">
                      <li className="flex items-start gap-2">
                        <span className="text-emerald-700">✓</span>
                        <span>Real-time communication with submerged AUVs</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-emerald-700">✓</span>
                        <span>Extended operational range beyond direct acoustic</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-emerald-700">✓</span>
                        <span>High-bandwidth uplink for sensor data</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-emerald-700">✓</span>
                        <span>GPS/time sync relay to submerged vehicles</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-emerald-700">✓</span>
                        <span>Satellite/cellular backhaul capability</span>
                      </li>
                    </ul>
                  </CardContent>
                </Card>
              </div>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure network and simulate relay system</p>
                  <p className="text-sm mt-2">
                    Gateway buoys enable real-time C2 and data exfil from underwater platforms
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
