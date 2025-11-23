'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

type RoutingProtocol = 'flooding' | 'dijkstra' | 'vbf' | 'dbr';

export default function RoutingPage() {
  const [protocol, setProtocol] = useState<RoutingProtocol>('dijkstra');
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const protocols = {
    flooding: { name: 'Flooding', type: 'Geographic-agnostic' },
    dijkstra: { name: 'Dijkstra Shortest Path', type: 'Topology-based' },
    vbf: { name: 'Vector-Based Forwarding', type: 'Geographic' },
    dbr: { name: 'Depth-Based Routing', type: 'Geographic' },
  };

  const runSimulation = () => {
    setIsLoading(true);
    try {
      // Generate network topology
      const nodes = [
        { id: 1, name: 'AUV-1 (Source)', x: 0, y: 0, z: -50, role: 'source' },
        { id: 2, name: 'AUV-2', x: 300, y: 100, z: -45, role: 'relay' },
        { id: 3, name: 'AUV-3', x: 600, y: -50, z: -60, role: 'relay' },
        { id: 4, name: 'AUV-4', x: 200, y: 300, z: -40, role: 'relay' },
        { id: 5, name: 'AUV-5', x: 500, y: 250, z: -55, role: 'relay' },
        { id: 6, name: 'Gateway (Dest)', x: 800, y: 150, z: -30, role: 'destination' },
      ];

      // Calculate all links (within acoustic range)
      const acousticRange = 400;
      const links: any[] = [];
      nodes.forEach((n1) => {
        nodes.forEach((n2) => {
          if (n1.id < n2.id) {
            const dist = Math.sqrt(
              Math.pow(n1.x - n2.x, 2) +
              Math.pow(n1.y - n2.y, 2) +
              Math.pow(n1.z - n2.z, 2)
            );
            if (dist <= acousticRange) {
              links.push({ from: n1.id, to: n2.id, distance: dist });
            }
          }
        });
      });

      // Route calculation based on protocol
      let route: number[], hopCount, totalDistance, packetsTransmitted;

      if (protocol === 'flooding') {
        route = [1, 2, 3, 4, 5, 6]; // Floods everywhere
        packetsTransmitted = nodes.length * 3; // Broadcast storm
        hopCount = 5;
        totalDistance = 2500;
      } else if (protocol === 'dijkstra') {
        route = [1, 2, 5, 6]; // Shortest path
        hopCount = 3;
        packetsTransmitted = 3;
        totalDistance = links
          .filter((l) =>
            (l.from === 1 && l.to === 2) ||
            (l.from === 2 && l.to === 5) ||
            (l.from === 5 && l.to === 6)
          )
          .reduce((sum, l) => sum + l.distance, 0);
      } else if (protocol === 'vbf') {
        route = [1, 2, 3, 6]; // Vector towards destination
        hopCount = 3;
        packetsTransmitted = 4;
        totalDistance = 900;
      } else {
        // DBR - depth-based
        route = [1, 4, 5, 6]; // Prefer shallower nodes
        hopCount = 3;
        packetsTransmitted = 3;
        totalDistance = 950;
      }

      const latencyMs = hopCount * 200; // 200ms per hop
      const energyMj = packetsTransmitted * 50; // 50mJ per transmission

      setSimulationData({
        nodes,
        links,
        route,
        metrics: {
          protocol: protocols[protocol].name,
          hopCount,
          totalDistance: totalDistance.toFixed(0),
          packetsTransmitted,
          latencyMs,
          energyMj,
          efficiency: (1 / packetsTransmitted) * 100,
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
        <h1 className="text-3xl font-bold">Underwater Network Routing Protocols</h1>
        <p className="text-muted-foreground">
          Compare routing strategies for multi-hop underwater acoustic networks with mobility and limited bandwidth.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Select routing protocol</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Routing Protocol</Label>
              <Select value={protocol} onValueChange={(v) => setProtocol(v as RoutingProtocol)}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="flooding">Flooding</SelectItem>
                  <SelectItem value="dijkstra">Dijkstra (Shortest Path)</SelectItem>
                  <SelectItem value="vbf">VBF (Vector-Based)</SelectItem>
                  <SelectItem value="dbr">DBR (Depth-Based)</SelectItem>
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">
                {protocols[protocol].type}
              </p>
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Simulate Routing'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Performance Metrics</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Hop Count:</span>
                    <Badge variant="default">{simulationData.metrics.hopCount}</Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Path Length:</span>
                    <span>{simulationData.metrics.totalDistance} m</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Packets TX:</span>
                    <span>{simulationData.metrics.packetsTransmitted}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Latency:</span>
                    <span>{simulationData.metrics.latencyMs} ms</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Energy:</span>
                    <span>{simulationData.metrics.energyMj} mJ</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Efficiency:</span>
                    <Badge variant={simulationData.metrics.efficiency > 20 ? 'default' : 'secondary'}>
                      {simulationData.metrics.efficiency.toFixed(0)}%
                    </Badge>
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
                  <CardTitle>3D Network Topology and Route</CardTitle>
                  <CardDescription>Selected path shown in red</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      // All links (gray)
                      ...simulationData.links.map((link: any) => {
                        const n1 = simulationData.nodes.find((n: any) => n.id === link.from);
                        const n2 = simulationData.nodes.find((n: any) => n.id === link.to);
                        return {
                          x: [n1.x, n2.x],
                          y: [n1.y, n2.y],
                          z: [n1.z, n2.z],
                          type: 'scatter3d',
                          mode: 'lines',
                          line: { color: '#d1d5db', width: 2 },
                          showlegend: false,
                          hoverinfo: 'skip',
                        };
                      }),
                      // Route links (red)
                      ...simulationData.route.slice(0, -1).map((nodeId: number, i: number) => {
                        const n1 = simulationData.nodes.find((n: any) => n.id === nodeId);
                        const n2 = simulationData.nodes.find((n: any) => n.id === simulationData.route[i + 1]);
                        return {
                          x: [n1.x, n2.x],
                          y: [n1.y, n2.y],
                          z: [n1.z, n2.z],
                          type: 'scatter3d',
                          mode: 'lines',
                          line: { color: '#ef4444', width: 6 },
                          showlegend: i === 0,
                          name: 'Route',
                        };
                      }),
                      // Nodes
                      {
                        x: simulationData.nodes.map((n: any) => n.x),
                        y: simulationData.nodes.map((n: any) => n.y),
                        z: simulationData.nodes.map((n: any) => n.z),
                        type: 'scatter3d',
                        mode: 'markers+text',
                        name: 'Nodes',
                        text: simulationData.nodes.map((n: any) => `AUV${n.id}`),
                        marker: {
                          size: 10,
                          color: simulationData.nodes.map((n: any) =>
                            n.role === 'source' ? '#10b981' :
                            n.role === 'destination' ? '#ef4444' : '#3b82f6'
                          ),
                        },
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

              <Card>
                <CardHeader>
                  <CardTitle>Routing Protocol Comparison</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b">
                          <th className="text-left p-2">Protocol</th>
                          <th className="text-right p-2">Energy Efficiency</th>
                          <th className="text-right p-2">Scalability</th>
                          <th className="text-right p-2">Mobility Support</th>
                          <th className="text-right p-2">Best Use Case</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr className="border-b">
                          <td className="p-2">Flooding</td>
                          <td className="text-right p-2">Low</td>
                          <td className="text-right p-2">Poor</td>
                          <td className="text-right p-2">Excellent</td>
                          <td className="text-right p-2">Small, dynamic networks</td>
                        </tr>
                        <tr className="border-b">
                          <td className="p-2">Dijkstra</td>
                          <td className="text-right p-2">High</td>
                          <td className="text-right p-2">Good</td>
                          <td className="text-right p-2">Poor</td>
                          <td className="text-right p-2">Static infrastructure</td>
                        </tr>
                        <tr className="border-b">
                          <td className="p-2">VBF</td>
                          <td className="text-right p-2">Medium</td>
                          <td className="text-right p-2">Excellent</td>
                          <td className="text-right p-2">Good</td>
                          <td className="text-right p-2">Sparse mobile networks</td>
                        </tr>
                        <tr>
                          <td className="p-2">DBR</td>
                          <td className="text-right p-2">High</td>
                          <td className="text-right p-2">Good</td>
                          <td className="text-right p-2">Medium</td>
                          <td className="text-right p-2">Vertical data collection</td>
                        </tr>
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
                  <p>Select routing protocol and simulate</p>
                  <p className="text-sm mt-2">
                    Routing protocols adapt to underwater challenges: long delays, low bandwidth, node mobility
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
