'use client';

import React from 'react';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

export default function NavigationSimulationsPage() {
  const simulations = [
    {
      title: 'INS Drift Simulation',
      path: '/simulations/nav/ins',
      description: 'Visualize unbounded position drift from IMU errors without aiding',
      features: ['Gyro/accel noise models', 'Quadratic error growth', 'Drift percentage metrics'],
      difficulty: 'Beginner',
    },
    {
      title: 'DVL Velocity Measurements',
      path: '/simulations/nav/dvl',
      description: 'Doppler Velocity Log bottom-lock and water-track measurements',
      features: ['Janus-geometry beam model', 'Altitude measurements', 'Dead-reckoning'],
      difficulty: 'Beginner',
    },
    {
      title: 'LBL Acoustic Positioning',
      path: '/simulations/nav/lbl',
      description: 'Long Baseline positioning with GDOP analysis and transponder geometry',
      features: ['Trilateration algorithm', 'GDOP heatmaps', 'CEP accuracy metrics'],
      difficulty: 'Intermediate',
    },
    {
      title: 'Extended Kalman Filter',
      path: '/simulations/nav/ekf',
      description: '15-state EKF fusing INS, DVL, LBL, and pressure sensors',
      features: ['Multi-sensor fusion', 'Covariance analysis', '0.07% drift (measured)'],
      difficulty: 'Advanced',
    },
    {
      title: 'Terrain-Aided Navigation',
      path: '/simulations/nav/tan',
      description: 'Position correction using bathymetric maps and altimeter measurements',
      features: ['3D terrain visualization', '3\u20135x error reduction (measured)', 'Correlation matching'],
      difficulty: 'Advanced',
    },
    {
      title: 'USBL Positioning',
      path: '/simulations/nav/usbl',
      description: 'Ultra-Short Baseline tracking from surface vessel to underwater vehicle',
      features: ['Range and angle measurements', 'Real-time tracking', '< 2m accuracy'],
      difficulty: 'Intermediate',
    },
    {
      title: 'Monte Carlo Analysis',
      path: '/simulations/nav/monte-carlo',
      description: 'Statistical uncertainty analysis with multiple simulation runs',
      features: ['CEP confidence bounds', 'Error distributions', 'Mission planning'],
      difficulty: 'Advanced',
    },
    {
      title: 'IMU Characterization',
      path: '/simulations/nav/imu',
      description: 'Analyze sensor error characteristics across Consumer to Strategic grades',
      features: ['Allan deviation', 'Bias instability', 'Cost/performance tradeoffs'],
      difficulty: 'Intermediate',
    },
  ];

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Navigation Simulations</h1>
        <p className="text-muted-foreground">
          Comprehensive simulations for multi-sensor fusion navigation in GPS-denied underwater environments.
        </p>
      </div>

      <Card className="bg-gradient-to-r from-blue-50 to-cyan-50 dark:from-blue-950 dark:to-cyan-950">
        <CardHeader>
          <CardTitle>About Navigation Systems</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm">
            Autonomous underwater vehicles operate in GPS-denied environments requiring sophisticated sensor fusion.
            AURORA-NAV demonstrates production-grade algorithms combining inertial navigation, acoustic positioning,
            and terrain correlation, achieving meter-level accuracy (≈1.5 m
            final error in the verified full-fusion run).
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div className="space-y-1">
              <div className="font-semibold text-blue-600 dark:text-blue-400">Inertial Navigation</div>
              <p className="text-muted-foreground">
                High-rate IMU integration provides dead-reckoning between absolute position fixes with
                unbounded drift on the order of 1–2% of distance traveled
                when unaided.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-cyan-600 dark:text-cyan-400">Acoustic Positioning</div>
              <p className="text-muted-foreground">
                LBL/USBL transponder networks provide absolute positioning at
                ≈1–2 m CEP with realistic range noise (0.21 m CEP measured
                in simulation with a 500 m square array).
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-teal-600 dark:text-teal-400">Sensor Fusion</div>
              <p className="text-muted-foreground">
                The 15-state Extended Kalman Filter combines all sensors: the
                verified full-fusion run measures 0.07% drift and ~300x
                improvement over unaided INS.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {simulations.map((simulation) => (
          <Card key={simulation.path} className="flex flex-col">
            <CardHeader>
              <div className="flex items-start justify-between mb-2">
                <CardTitle className="text-lg">{simulation.title}</CardTitle>
                <Badge variant="outline" className="text-xs">
                  {simulation.difficulty}
                </Badge>
              </div>
              <CardDescription>{simulation.description}</CardDescription>
            </CardHeader>
            <CardContent className="flex-1 flex flex-col justify-between">
              <div className="space-y-2 mb-4">
                <p className="text-xs font-semibold text-muted-foreground">Key Features:</p>
                <ul className="text-xs space-y-1">
                  {simulation.features.map((feature, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-blue-600 dark:text-blue-400">•</span>
                      <span>{feature}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <Link href={simulation.path}>
                <Button className="w-full" variant="default">
                  Launch Simulation
                </Button>
              </Link>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Learning Path</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            <div>
              <div className="font-semibold mb-2">1. Fundamentals (Beginner)</div>
              <p className="text-sm text-muted-foreground">
                Start with <strong>INS Drift</strong> and <strong>DVL</strong> simulations to understand basic sensor
                characteristics and error sources in underwater navigation.
              </p>
            </div>
            <div>
              <div className="font-semibold mb-2">2. Acoustic Systems (Intermediate)</div>
              <p className="text-sm text-muted-foreground">
                Progress to <strong>LBL</strong>, <strong>USBL</strong>, and <strong>IMU Characterization</strong> to learn
                acoustic positioning and sensor quality tradeoffs.
              </p>
            </div>
            <div>
              <div className="font-semibold mb-2">3. Advanced Fusion (Advanced)</div>
              <p className="text-sm text-muted-foreground">
                Master <strong>EKF</strong>, <strong>TAN</strong>, and <strong>Monte Carlo</strong> for complete
                multi-sensor fusion, map-aided navigation, and statistical analysis.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
