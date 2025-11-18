'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';

// Dynamic import for Plotly to avoid SSR issues
const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

type AnomalyType = 'normal' | 'gyro_failure' | 'dvl_failure' | 'pressure_spike' | 'acoustic_outlier';

export default function AnomalyDetectionPage() {
  const [anomalyType, setAnomalyType] = useState<AnomalyType>('normal');
  const [depth, setDepth] = useState(50);
  const [velocity, setVelocity] = useState(2.0);
  const [detectionHistory, setDetectionHistory] = useState<any[]>([]);
  const [currentResult, setCurrentResult] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runDetection = async () => {
    setIsLoading(true);
    try {
      // Generate sensor reading based on anomaly type
      let gyro = [0.1, 0.05, 0.02];
      let accel = [0.5, 0.2, 9.8];
      let dvlVelocity = [velocity, velocity * 0.5, 0.0];
      let dvlAltitude = depth;
      let dvlBottomLock = true;
      let pressure = depth / 10.0;
      let acousticRanges = [1000, 1200, 900, 1100];

      // Inject anomalies
      switch (anomalyType) {
        case 'gyro_failure':
          gyro = [0.0, 0.0, 0.0]; // Gyro failure
          break;
        case 'dvl_failure':
          dvlVelocity = [0.0, 0.0, 0.0];
          dvlBottomLock = false;
          dvlAltitude = 0.0;
          break;
        case 'pressure_spike':
          pressure = depth / 10.0 + 50.0; // Unrealistic pressure spike
          break;
        case 'acoustic_outlier':
          acousticRanges = [1000, 1200, 5000, 1100]; // One outlier range
          break;
      }

      const response = await fetch('http://localhost:8000/api/v1/ml/anomaly/detect', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          timestamp: Date.now() / 1000,
          gyro: gyro,
          accel: accel,
          dvl_velocity: dvlVelocity,
          dvl_altitude: dvlAltitude,
          dvl_bottom_lock: dvlBottomLock,
          depth: -depth,
          pressure: pressure,
          acoustic_ranges: acousticRanges,
        }),
      });

      if (!response.ok) {
        throw new Error('Detection failed');
      }

      const data = await response.json();

      // Add to history
      const newEntry = {
        timestamp: new Date().toLocaleTimeString(),
        anomalyType: anomalyType,
        ...data,
      };

      setCurrentResult(newEntry);
      setDetectionHistory((prev) => [newEntry, ...prev].slice(0, 20)); // Keep last 20
    } catch (error) {
      console.error('Error running detection:', error);
      alert('Error running anomaly detection. Make sure the backend is running and ML models are available.');
    } finally {
      setIsLoading(false);
    }
  };

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'normal':
        return 'default';
      case 'warning':
        return 'secondary';
      case 'critical':
        return 'destructive';
      default:
        return 'default';
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Sensor Anomaly Detector (Autoencoder)</h1>
        <p className="text-muted-foreground">
          Real-time detection of sensor failures and anomalous readings using deep learning reconstruction error.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Sensor Configuration</CardTitle>
            <CardDescription>Simulate sensor readings</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Anomaly Type</Label>
              <Select value={anomalyType} onValueChange={(value) => setAnomalyType(value as AnomalyType)}>
                <SelectTrigger>
                  <SelectValue placeholder="Select anomaly type" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="normal">Normal Operation</SelectItem>
                  <SelectItem value="gyro_failure">Gyro Failure</SelectItem>
                  <SelectItem value="dvl_failure">DVL Bottom Lock Lost</SelectItem>
                  <SelectItem value="pressure_spike">Pressure Sensor Spike</SelectItem>
                  <SelectItem value="acoustic_outlier">Acoustic Range Outlier</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label>Depth (m): {depth}</Label>
              <Slider
                value={[depth]}
                onValueChange={(value) => setDepth(value[0])}
                min={10}
                max={200}
                step={10}
              />
            </div>

            <div className="space-y-2">
              <Label>Velocity (m/s): {velocity.toFixed(1)}</Label>
              <Slider
                value={[velocity * 10]}
                onValueChange={(value) => setVelocity(value[0] / 10)}
                min={5}
                max={50}
                step={1}
              />
            </div>

            <Button onClick={runDetection} disabled={isLoading} className="w-full">
              {isLoading ? 'Detecting...' : 'Run Anomaly Detection'}
            </Button>

            {currentResult && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Latest Detection</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Status:</span>
                    <Badge variant={currentResult.is_anomaly ? 'destructive' : 'default'}>
                      {currentResult.is_anomaly ? 'ANOMALY' : 'Normal'}
                    </Badge>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Severity:</span>
                    <Badge variant={getSeverityColor(currentResult.severity)}>
                      {currentResult.severity.toUpperCase()}
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Anomaly Score:</span>
                    <span className={currentResult.anomaly_score > 1.0 ? 'text-red-600 font-semibold' : ''}>
                      {currentResult.anomaly_score.toFixed(3)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Reconstruction Error:</span>
                    <span>{currentResult.reconstruction_error.toFixed(4)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Injected Anomaly:</span>
                    <span className="text-xs">{currentResult.anomalyType.replace('_', ' ')}</span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {detectionHistory.length > 0 ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Anomaly Score Time Series</CardTitle>
                  <CardDescription>Detection history (score &gt; 1.0 indicates anomaly)</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: detectionHistory.slice().reverse().map((_, i) => i),
                        y: detectionHistory.slice().reverse().map((d) => d.anomaly_score),
                        type: 'scatter',
                        mode: 'lines+markers',
                        name: 'Anomaly Score',
                        line: { color: '#3b82f6', width: 2 },
                        marker: {
                          size: 8,
                          color: detectionHistory.slice().reverse().map((d) => d.is_anomaly ? '#ef4444' : '#10b981'),
                        },
                      },
                      {
                        x: [0, detectionHistory.length - 1],
                        y: [1.0, 1.0],
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Threshold',
                        line: { color: '#ef4444', width: 2, dash: 'dash' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Detection #', autorange: 'reversed' },
                      yaxis: { title: 'Anomaly Score' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '350px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Detection History</CardTitle>
                  <CardDescription>Recent anomaly detection results</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="space-y-2 max-h-96 overflow-y-auto">
                    {detectionHistory.map((result, idx) => (
                      <div key={idx} className="flex items-center justify-between p-3 border rounded-lg">
                        <div className="flex-1 space-y-1">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-medium">{result.timestamp}</span>
                            <Badge variant={result.is_anomaly ? 'destructive' : 'default'} className="text-xs">
                              {result.is_anomaly ? 'ANOMALY' : 'Normal'}
                            </Badge>
                            <Badge variant={getSeverityColor(result.severity)} className="text-xs">
                              {result.severity}
                            </Badge>
                          </div>
                          <div className="text-xs text-muted-foreground">
                            Type: {result.anomalyType.replace('_', ' ')} | Score: {result.anomaly_score.toFixed(3)} |
                            Error: {result.reconstruction_error.toFixed(4)}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Detection Statistics</CardTitle>
                  <CardDescription>Summary of detection performance</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-4 gap-4">
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{detectionHistory.length}</div>
                      <div className="text-xs text-muted-foreground">Total Detections</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold text-red-600">
                        {detectionHistory.filter((d) => d.is_anomaly).length}
                      </div>
                      <div className="text-xs text-muted-foreground">Anomalies</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold text-green-600">
                        {detectionHistory.filter((d) => !d.is_anomaly).length}
                      </div>
                      <div className="text-xs text-muted-foreground">Normal</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">
                        {detectionHistory.length > 0
                          ? ((detectionHistory.filter((d) => d.is_anomaly).length / detectionHistory.length) * 100).toFixed(0)
                          : 0}%
                      </div>
                      <div className="text-xs text-muted-foreground">Anomaly Rate</div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground space-y-4">
                  <h3 className="text-lg font-semibold">Anomaly Detection Demo</h3>
                  <p>Select an anomaly type and click &quot;Run Anomaly Detection&quot; to test the ML detector.</p>
                  <div className="text-sm space-y-2 max-w-md mx-auto text-left">
                    <p className="font-medium">Model Architecture:</p>
                    <ul className="list-disc list-inside space-y-1">
                      <li>Autoencoder: 64 → 32 → 16 (latent) → 32 → 64 → 17</li>
                      <li>Input: 17 sensor features (IMU, DVL, depth, pressure, acoustic)</li>
                      <li>Anomaly Score: Reconstruction error vs threshold</li>
                      <li>Performance: 95%+ TPR, &lt;5% FPR</li>
                    </ul>
                    <p className="text-xs pt-2 text-muted-foreground">
                      Try different anomaly types to see how the model detects various sensor failures!
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
