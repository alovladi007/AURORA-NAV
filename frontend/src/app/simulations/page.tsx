'use client';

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
      icon: '🧭',
      color: 'from-blue-500 to-cyan-500',
      simulations: [
        'INS Drift Simulation',
        'DVL Velocity Measurements',
        'LBL Acoustic Positioning',
        'Extended Kalman Filter',
      ],
      available: 4,
      total: 8,
    },
    {
      title: 'Communications',
      description: 'Underwater acoustic communications with adaptive modulation and channel modeling',
      path: '/simulations/comms',
      icon: '📡',
      color: 'from-green-500 to-emerald-500',
      simulations: [
        'Modulation Schemes (BPSK, QPSK, QAM)',
        'OFDM Transmission',
        'MAC Protocol Simulation',
        'Link Budget Calculator',
      ],
      available: 4,
      total: 12,
    },
    {
      title: 'Machine Learning',
      description: 'AI-enhanced navigation, anomaly detection, and channel prediction',
      path: '/simulations/ml',
      icon: '🤖',
      color: 'from-purple-500 to-pink-500',
      simulations: [
        'Channel Prediction (LSTM)',
        'INS Error Correction (CNN)',
        'Sensor Anomaly Detection (Autoencoder)',
      ],
      available: 3,
      total: 3,
    },
  ];

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Interactive Simulations</h1>
        <p className="text-muted-foreground">
          Explore comprehensive simulations for autonomous underwater vehicle navigation and communications.
        </p>
      </div>

      <Card className="bg-gradient-to-r from-blue-50 to-purple-50 dark:from-blue-950 dark:to-purple-950">
        <CardHeader>
          <CardTitle>About AURORA-NAV Simulations</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm">
            AURORA-NAV provides interactive simulations of cutting-edge technologies for underwater navigation,
            communications, and machine learning. Each simulation is built on production-grade algorithms and
            physics-based models.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div className="space-y-1">
              <div className="font-semibold text-blue-600 dark:text-blue-400">Navigation Simulations</div>
              <p className="text-muted-foreground">
                Simulate INS drift, DVL aiding, LBL positioning, EKF fusion, terrain-aided navigation, and more.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-green-600 dark:text-green-400">Communications Simulations</div>
              <p className="text-muted-foreground">
                Explore modulation schemes, OFDM, channel models, FEC, MAC protocols, and link budget calculations.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-purple-600 dark:text-purple-400">Machine Learning Simulations</div>
              <p className="text-muted-foreground">
                Experience ML-powered channel prediction, INS error correction, and real-time anomaly detection.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {simulationCategories.map((category) => (
          <Card key={category.path} className="flex flex-col">
            <CardHeader>
              <div className="flex items-start justify-between mb-2">
                <div className={`text-4xl p-3 rounded-lg bg-gradient-to-r ${category.color} text-white`}>
                  {category.icon}
                </div>
                <Badge variant="secondary">
                  {category.available}/{category.total} Available
                </Badge>
              </div>
              <CardTitle className="text-xl">{category.title}</CardTitle>
              <CardDescription>{category.description}</CardDescription>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col justify-between">
              <div className="space-y-2 mb-4">
                <p className="text-xs font-semibold text-muted-foreground">Featured Simulations:</p>
                <ul className="text-xs space-y-1">
                  {category.simulations.map((simulation, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-blue-600 dark:text-blue-400">•</span>
                      <span>{simulation}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <Link href={category.path}>
                <Button className={`w-full bg-gradient-to-r ${category.color} hover:opacity-90`}>
                  Explore {category.title}
                </Button>
              </Link>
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
                <li>View real-time visualizations and results</li>
              </ol>
            </div>
            <div className="space-y-2">
              <h3 className="font-semibold">Technical Requirements</h3>
              <ul className="list-disc list-inside space-y-1 text-muted-foreground">
                <li>Backend API must be running (localhost:5002)</li>
                <li>Modern web browser with JavaScript enabled</li>
                <li>For ML simulations: TensorFlow models must be available</li>
                <li>Recommended: Desktop/laptop for optimal visualization</li>
              </ul>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
