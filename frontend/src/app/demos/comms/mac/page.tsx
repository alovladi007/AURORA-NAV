'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function MACProtocolsPage() {
  const [numNodes, setNumNodes] = useState(5);
  const [packetRate, setPackketRate] = useState(0.1);
  const [duration, setDuration] = useState(100);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runComparison = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/communications/mac/compare', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          num_nodes: numNodes,
          packet_generation_rate_hz: packetRate,
          simulation_duration_s: duration,
          protocols: ['pure_aloha', 'slotted_aloha', 'csma_ca', 'tdma'],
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
        <h1 className="text-3xl font-bold">MAC Protocol Comparison</h1>
        <p className="text-muted-foreground">
          Compare ALOHA, CSMA/CA, and TDMA for underwater acoustic networks
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Network parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="nodes">Number of Nodes</Label>
              <Input
                id="nodes"
                type="number"
                value={numNodes}
                onChange={(e) => setNumNodes(parseInt(e.target.value))}
                min={2}
                max={20}
              />
            </div>

            <div className="space-y-2">
              <Label>Packet Rate (pkt/s/node): {packetRate.toFixed(2)}</Label>
              <Slider
                value={[packetRate * 100]}
                onValueChange={(value) => setPackketRate(value[0] / 100)}
                min={1}
                max={100}
                step={1}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="duration">Duration (seconds)</Label>
              <Input
                id="duration"
                type="number"
                value={duration}
                onChange={(e) => setDuration(parseInt(e.target.value))}
                min={10}
                max={500}
              />
            </div>

            <Button onClick={runComparison} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run Comparison'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-3">
                <h3 className="font-semibold">Best Protocol</h3>
                <div className="text-sm space-y-2">
                  {Object.entries(simulationData.results).map(([protocol, data]: [string, any]) => (
                    <div key={protocol} className="flex items-center justify-between">
                      <span className="capitalize">{protocol.replace('_', ' ')}</span>
                      <span className="font-medium">
                        {(data.throughput_bps / 1000).toFixed(1)} kbps
                      </span>
                    </div>
                  ))}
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
                  <CardTitle>Throughput Comparison</CardTitle>
                  <CardDescription>Network throughput for each protocol</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: Object.keys(simulationData.results).map((p: string) => p.replace('_', ' ')),
                        y: Object.values(simulationData.results).map((d: any) => d.throughput_bps / 1000),
                        type: 'bar',
                        name: 'Throughput',
                        marker: {
                          color: ['#ef4444', '#f59e0b', '#10b981', '#3b82f6'],
                        },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Protocol' },
                      yaxis: { title: 'Throughput (kbps)' },
                      margin: { l: 50, r: 30, t: 30, b: 80 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '350px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Packet Delivery Ratio</CardTitle>
                    <CardDescription>Success rate comparison</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: Object.keys(simulationData.results).map((p: string) => p.replace('_', ' ')),
                          y: Object.values(simulationData.results).map((d: any) => d.packet_delivery_ratio * 100),
                          type: 'bar',
                          name: 'PDR',
                          marker: { color: '#10b981' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Protocol' },
                        yaxis: { title: 'PDR (%)', range: [0, 100] },
                        margin: { l: 50, r: 30, t: 30, b: 80 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Average Delay</CardTitle>
                    <CardDescription>End-to-end latency</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: Object.keys(simulationData.results).map((p: string) => p.replace('_', ' ')),
                          y: Object.values(simulationData.results).map((d: any) => d.average_delay_s),
                          type: 'bar',
                          name: 'Delay',
                          marker: { color: '#f59e0b' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Protocol' },
                        yaxis: { title: 'Delay (s)' },
                        margin: { l: 50, r: 30, t: 30, b: 80 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Collision Probability</CardTitle>
                  <CardDescription>Packet collision rates</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: Object.keys(simulationData.results).map((p: string) => p.replace('_', ' ')),
                        y: Object.values(simulationData.results).map((d: any) => d.collision_probability * 100),
                        type: 'bar',
                        name: 'Collision Rate',
                        marker: { color: '#ef4444' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Protocol' },
                      yaxis: { title: 'Collision Probability (%)' },
                      margin: { l: 50, r: 30, t: 30, b: 80 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Protocol Details</CardTitle>
                  <CardDescription>Characteristics and trade-offs</CardDescription>
                </CardHeader>
                <CardContent>
                  <Tabs defaultValue="pure_aloha">
                    <TabsList className="grid w-full grid-cols-4">
                      <TabsTrigger value="pure_aloha">Pure ALOHA</TabsTrigger>
                      <TabsTrigger value="slotted_aloha">Slotted ALOHA</TabsTrigger>
                      <TabsTrigger value="csma_ca">CSMA/CA</TabsTrigger>
                      <TabsTrigger value="tdma">TDMA</TabsTrigger>
                    </TabsList>
                    <TabsContent value="pure_aloha" className="space-y-2">
                      <h4 className="font-semibold">Pure ALOHA</h4>
                      <p className="text-sm text-muted-foreground">
                        Transmit immediately when data is available. Simple but collision-prone.
                      </p>
                      <ul className="text-sm list-disc list-inside space-y-1">
                        <li>Maximum throughput: 18.4%</li>
                        <li>No synchronization required</li>
                        <li>Best for: Low traffic scenarios</li>
                      </ul>
                    </TabsContent>
                    <TabsContent value="slotted_aloha" className="space-y-2">
                      <h4 className="font-semibold">Slotted ALOHA</h4>
                      <p className="text-sm text-muted-foreground">
                        Transmit only at slot boundaries. Better than pure ALOHA.
                      </p>
                      <ul className="text-sm list-disc list-inside space-y-1">
                        <li>Maximum throughput: 36.8%</li>
                        <li>Requires time synchronization</li>
                        <li>Best for: Moderate traffic with time sync</li>
                      </ul>
                    </TabsContent>
                    <TabsContent value="csma_ca" className="space-y-2">
                      <h4 className="font-semibold">CSMA/CA</h4>
                      <p className="text-sm text-muted-foreground">
                        Sense channel before transmitting. Collision avoidance with backoff.
                      </p>
                      <ul className="text-sm list-disc list-inside space-y-1">
                        <li>Reduced collisions compared to ALOHA</li>
                        <li>Long propagation delays degrade performance underwater</li>
                        <li>Best for: Dense networks with short ranges</li>
                      </ul>
                    </TabsContent>
                    <TabsContent value="tdma" className="space-y-2">
                      <h4 className="font-semibold">TDMA</h4>
                      <p className="text-sm text-muted-foreground">
                        Dedicated time slots per node. Collision-free but requires coordination.
                      </p>
                      <ul className="text-sm list-disc list-inside space-y-1">
                        <li>No collisions, predictable delay</li>
                        <li>Requires synchronization and scheduling</li>
                        <li>Best for: Scheduled traffic, known node count</li>
                      </ul>
                    </TabsContent>
                  </Tabs>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and run comparison to see results</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
