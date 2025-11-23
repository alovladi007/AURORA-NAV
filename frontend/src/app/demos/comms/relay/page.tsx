'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function RelayPage() {
  const [numAUVs, setNumAUVs] = useState(3);
  const [auvDepth, setAuvDepth] = useState(50);
  const [buoySpacing, setBuoySpacing] = useState(500);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = () => {
    setIsLoading(true);
    try {
      // Generate AUV positions underwater
      const auvs = Array.from({ length: numAUVs }, (_, i) => ({
        id: i + 1,
        x: (i + 1) * 200 + Math.random() * 100,
        y: 100 + Math.random() * 200,
        z: -auvDepth - Math.random() * 20,
      }));

      // Generate relay buoy positions on surface
      const numBuoys = Math.ceil(numAUVs / 2) + 1;
      const buoys = Array.from({ length: numBuoys }, (_, i) => ({
        id: i + 1,
        x: i * buoySpacing,
        y: 150,
        z: 0,
      }));

      // Base station (shore/ship)
      const baseStation = { x: -200, y: 150, z: 0 };

      // Calculate connectivity
      const acousticRange = 1000; // meters
      const rfRange = 5000; // meters for surface RF

      const auvToBuoyLinks = auvs.flatMap((auv) =>
        buoys
          .filter((buoy) => {
            const dist = Math.sqrt(
              Math.pow(auv.x - buoy.x, 2) +
              Math.pow(auv.y - buoy.y, 2) +
              Math.pow(auv.z - buoy.z, 2)
            );
            return dist <= acousticRange;
          })
          .map((buoy) => ({ auv: auv.id, buoy: buoy.id }))
      );

      const buoyToBaseLinks = buoys.map((buoy) => ({
        buoy: buoy.id,
        distance: Math.sqrt(
          Math.pow(buoy.x - baseStation.x, 2) + Math.pow(buoy.y - baseStation.y, 2)
        ),
      }));

      // Network metrics
      const connectedAUVs = new Set(auvToBuoyLinks.map((l) => l.auv)).size;
      const latencyMs = 100 + numBuoys * 50; // Acoustic + processing + RF
      const throughputKbps = 1000 / (1 + numBuoys * 0.5); // Shared bandwidth

      setSimulationData({
        auvs,
        buoys,
        baseStation,
        auvToBuoyLinks,
        buoyToBaseLinks,
        metrics: {
          totalAUVs: numAUVs,
          connectedAUVs,
          numBuoys,
          latencyMs,
          throughputKbps,
          coverage: (connectedAUVs / numAUVs) * 100,
        },
      });
    } catch (error) {
      console.error('Error:', error);
      alert('Simulation error');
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
                      {simulationData.metrics.coverage.toFixed(0)}%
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
                    <span>{simulationData.metrics.latencyMs.toFixed(0)} ms</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Throughput:</span>
                    <span>{simulationData.metrics.throughputKbps.toFixed(0)} kbps</span>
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
                        <span className="text-green-600">✓</span>
                        <span>Real-time communication with submerged AUVs</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-green-600">✓</span>
                        <span>Extended operational range beyond direct acoustic</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-green-600">✓</span>
                        <span>High-bandwidth uplink for sensor data</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-green-600">✓</span>
                        <span>GPS/time sync relay to submerged vehicles</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <span className="text-green-600">✓</span>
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
