'use client';

import React from 'react';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

export default function MLSimulationsPage() {
  const simulations = [
    {
      title: 'Channel Prediction',
      description: 'LSTM-based prediction of future underwater acoustic channel states for proactive link management',
      path: '/simulations/ml/channel-prediction',
      features: [
        '2-layer LSTM (128 units)',
        'Predicts coherence BW, SNR, Doppler',
        '5-step prediction horizon',
        'Adaptive modulation support',
      ],
      status: 'available',
    },
    {
      title: 'INS Error Correction',
      description: 'Multi-input neural network for learning and correcting systematic INS drift patterns',
      path: '/simulations/ml/ins-correction',
      features: [
        'Multi-input CNN architecture',
        'Gyro + Accel time series processing',
        '30-50% position error reduction',
        'Multi-task: Position, Velocity, Attitude',
      ],
      status: 'available',
    },
    {
      title: 'Anomaly Detection',
      description: 'Autoencoder-based real-time detection of sensor failures and anomalous readings',
      path: '/simulations/ml/anomaly-detection',
      features: [
        'Autoencoder (16D latent space)',
        'Multi-sensor monitoring',
        '95%+ TPR, <5% FPR',
        'Real-time fault detection',
      ],
      status: 'available',
    },
  ];

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Machine Learning Simulations</h1>
        <p className="text-muted-foreground">
          Explore ML-enhanced capabilities for autonomous underwater vehicle navigation and communications.
        </p>
      </div>

      <Card className="bg-gradient-to-r from-blue-50 to-purple-50 dark:from-blue-950 dark:to-purple-950">
        <CardHeader>
          <CardTitle>About ML Models</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm">
            AURORA-NAV integrates three production-ready machine learning models to enhance navigation accuracy,
            communication reliability, and system safety:
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div className="space-y-1">
              <div className="font-semibold text-blue-600 dark:text-blue-400">Underwater Channel Predictor</div>
              <p className="text-muted-foreground">
                Predicts future channel states using LSTM networks, enabling proactive resource allocation and
                adaptive modulation selection.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-green-600 dark:text-green-400">INS Error Corrector</div>
              <p className="text-muted-foreground">
                Learns systematic INS drift patterns using multi-input CNNs, achieving 30-50% position error
                reduction beyond traditional EKF.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-purple-600 dark:text-purple-400">Sensor Anomaly Detector</div>
              <p className="text-muted-foreground">
                Detects sensor failures in real-time using autoencoder reconstruction error, critical for
                mission safety and reliability.
              </p>
            </div>
          </div>
          <div className="pt-4 border-t text-xs text-muted-foreground">
            <p className="font-medium mb-2">Model Specifications:</p>
            <ul className="list-disc list-inside space-y-1">
              <li>Framework: TensorFlow 2.13+</li>
              <li>Inference Latency: &lt;10ms per prediction</li>
              <li>Training: Synthetic + Real mission data</li>
              <li>Deployment: REST API endpoints at /api/v1/ml/*</li>
            </ul>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {simulations.map((simulation) => (
          <Card key={simulation.path} className="flex flex-col">
            <CardHeader>
              <div className="flex items-start justify-between">
                <div className="space-y-1">
                  <CardTitle className="text-lg">{simulation.title}</CardTitle>
                  {simulation.status === 'available' && (
                    <Badge variant="default" className="text-xs">
                      Available
                    </Badge>
                  )}
                </div>
              </div>
              <CardDescription className="text-sm">{simulation.description}</CardDescription>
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
          <CardTitle>Technical Documentation</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div className="space-y-2">
              <h3 className="font-semibold">Training Your Own Models</h3>
              <p className="text-muted-foreground text-xs">
                All models support training on custom datasets. Collect mission data and use the training API
                endpoints to fine-tune models for your specific vehicle and environment.
              </p>
              <code className="block bg-muted p-2 rounded text-xs">
                POST /api/v1/ml/channel/train
                <br />
                POST /api/v1/ml/ins/train
                <br />
                POST /api/v1/ml/anomaly/train
              </code>
            </div>
            <div className="space-y-2">
              <h3 className="font-semibold">API Integration</h3>
              <p className="text-muted-foreground text-xs">
                Integrate ML predictions into your mission planning and real-time control systems via REST API.
                All endpoints return JSON with predictions and confidence scores.
              </p>
              <code className="block bg-muted p-2 rounded text-xs">
                POST /api/v1/ml/channel/predict
                <br />
                POST /api/v1/ml/ins/correct
                <br />
                POST /api/v1/ml/anomaly/detect
              </code>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
