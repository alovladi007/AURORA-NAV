'use client';

import { Compass, Radio, Cpu } from 'lucide-react';

import React from 'react';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

export default function SimulationsPage() {
  const simulationCategories = [
    {
      title: 'Navigation',
      description: 'Multi-sensor fusion for AUV navigation in GPS-denied underwater environments',
      path: '/simulations/nav',
      icon: <Compass className="h-6 w-6" />,
      simulations: [
        'INS Drift Simulation',
        'DVL Velocity Measurements',
        'LBL Acoustic Positioning',
        'Extended Kalman Filter',
      ],
      count: '8 simulations',
    },
    {
      title: 'Communications',
      description: 'Underwater acoustic communications with adaptive modulation and channel modeling',
      path: '/simulations/comms',
      icon: <Radio className="h-6 w-6" />,
      simulations: [
        'Modulation Schemes (BPSK, QPSK, QAM)',
        'OFDM Transmission',
        'MAC Protocol Simulation',
        'Link Budget Calculator',
      ],
      count: '11 simulations',
    },
    {
      title: 'Machine Learning',
      description: 'Buoy forecasts, Ocean AI and three synthetic vehicle experiments',
      path: '/simulations/ml',
      icon: <Cpu className="h-6 w-6" />,
      simulations: [
        'Wave forecast comparison',
        'Ocean AI',
        'Channel prediction',
        'Inertial drift experiment',
        'Sensor anomaly detection',
      ],
      count: '5 research labs',
    },
  ];

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Interactive Simulations</h1>
        <p className="text-muted-foreground">
          Explore navigation, communications and machine learning for autonomous underwater vehicles.
        </p>
      </div>

      <div className="rounded-xl bg-ink p-6 text-white">
        <h2 className="text-xl font-semibold">Research with measured data</h2>
        <p className="my-3 max-w-3xl text-sm leading-6">
          Open GeoAntilles to compare historical buoy observations, replay Atlantic storms
          or inspect an ocean profile. The vehicle simulations below use controlled scenarios.
        </p>
        <Link href="/geoantilles" className="underline underline-offset-4">Open GeoAntilles →</Link>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {simulationCategories.map((category) => (
          <Card key={category.path} className="flex flex-col">
            <CardHeader>
              <div className="flex items-start justify-between mb-2">
                <div aria-hidden="true" className="p-3 rounded-lg bg-ink text-white">
                  {category.icon}
                </div>
                <Badge variant="secondary">
                  {category.count}
                </Badge>
              </div>
              <CardTitle className="text-xl">{category.title}</CardTitle>
              <CardDescription>{category.description}</CardDescription>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col justify-between">
              <div className="space-y-2 mb-4">
                <p className="text-xs font-semibold text-muted-foreground">Featured experiments</p>
                <ul className="text-xs space-y-1">
                  {category.simulations.map((simulation, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-accent">•</span>
                      <span>{simulation}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <Button asChild className="w-full bg-ink hover:opacity-90">
                <Link href={category.path}>Explore {category.title}</Link>
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Getting Started</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-sm">
            <div className="space-y-2">
              <h3 className="font-semibold">Running Simulations</h3>
              <ol className="list-decimal list-inside space-y-1 text-muted-foreground">
                <li>Select a simulation category (Navigation, Communications, or ML)</li>
                <li>Choose a specific simulation from the available options</li>
                <li>Configure parameters using the interactive controls</li>
                <li>Click &quot;Run Simulation&quot; or &quot;Predict&quot; to execute</li>
                <li>Inspect the plotted results and units</li>
              </ol>
            </div>
            <div className="space-y-2">
              <h3 className="font-semibold">Technical Requirements</h3>
              <ul className="list-disc list-inside space-y-1 text-muted-foreground">
                <li>Start the backend API (default port 8000)</li>
                <li>Modern web browser with JavaScript enabled</li>
                <li>The vehicle labs include analytical baselines and can run without TensorFlow</li>
                <li>A larger screen makes it easier to compare multiple plots</li>
              </ul>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
