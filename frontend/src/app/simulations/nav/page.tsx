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
      features: ['Sensor noise controls', 'Horizontal error history', 'Drift percentage metrics'],
      difficulty: 'Beginner',
    },
    {
      title: 'DVL Velocity Measurements',
      path: '/simulations/nav/dvl',
      description: 'Compare inertial drift with simulated Doppler velocity measurements',
      features: ['Velocity noise', 'Bottom-lock availability', 'Dead-reckoning'],
      difficulty: 'Beginner',
    },
    {
      title: 'LBL Acoustic Positioning',
      path: '/simulations/nav/lbl',
      description: 'Examine horizontal fixes from a fixed square array of four transponders',
      features: ['Repeatable seeded runs', 'GDOP heatmaps', 'Median radial error'],
      difficulty: 'Intermediate',
    },
    {
      title: 'Extended Kalman Filter',
      path: '/simulations/nav/ekf',
      description: '15-state EKF fusing INS, DVL, LBL, and pressure sensors',
      features: ['Multi-sensor fusion', 'Covariance analysis', 'Sensor update counts'],
      difficulty: 'Advanced',
    },
    {
      title: 'Terrain-Aided Navigation',
      path: '/simulations/nav/tan',
      description: 'Compare simulated tracks over synthetic bathymetry',
      features: ['3D terrain visualization', 'Accepted terrain fixes', 'Correlation matching'],
      difficulty: 'Advanced',
    },
    {
      title: 'USBL Positioning',
      path: '/simulations/nav/usbl',
      description: 'Explore the effect of noisy range, azimuth and elevation readings on a circular path',
      features: ['Range and angle measurements', '3D simulated fixes', 'Position error statistics'],
      difficulty: 'Intermediate',
    },
    {
      title: 'Monte Carlo Analysis',
      path: '/simulations/nav/monte-carlo',
      description: 'Statistical uncertainty analysis with multiple simulation runs',
      features: ['Error percentiles', 'Error distributions', 'Sample trajectories'],
      difficulty: 'Advanced',
    },
    {
      title: 'IMU Characterization',
      path: '/simulations/nav/imu',
      description: 'Compare six simulated channels from a stationary inertial measurement unit',
      features: ['Allan deviation', 'Per-axis statistics', 'Static reference subtraction'],
      difficulty: 'Intermediate',
    },
  ];

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Navigation Simulations</h1>
        <p className="text-muted-foreground">
          Explore synthetic sensor readings, trajectory errors and uncertainty across eight experiments.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>About Navigation Systems</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm">
            Each experiment compares an estimate with a simulated reference. The reported errors belong
            to that run and do not establish accuracy for field equipment.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div className="space-y-1">
              <div className="font-semibold text-accent">Inertial measurements</div>
              <p className="text-muted-foreground">
                Inspect the angular rate and specific force recorded by a stationary model.
                The INS experiment separately illustrates how integration errors accumulate.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-ink-body">Acoustic positioning</div>
              <p className="text-muted-foreground">
                The LBL example reports horizontal errors from a square array. The USBL example
                measures three-dimensional error from simulated range and angle readings.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-teal-600">Sensor fusion</div>
              <p className="text-muted-foreground">
                Compare the filter’s estimated horizontal uncertainty with its observed error on
                the reference path. Update counts show which simulated sensors contributed.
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
                      <span className="text-accent">•</span>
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
              <div className="font-semibold mb-2">2. Sensor models (Intermediate)</div>
              <p className="text-sm text-muted-foreground">
                Progress to <strong>LBL</strong>, <strong>USBL</strong>, and <strong>IMU Characterization</strong> to learn
                how simulated measurements and reference values differ.
              </p>
            </div>
            <div>
              <div className="font-semibold mb-2">3. Advanced Fusion (Advanced)</div>
              <p className="text-sm text-muted-foreground">
                Compare <strong>EKF</strong>, <strong>TAN</strong>, and <strong>Monte Carlo</strong> for
                multi-sensor fusion, map-aided navigation, and statistical analysis.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
