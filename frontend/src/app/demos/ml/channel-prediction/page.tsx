'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';

// Dynamic import for Plotly to avoid SSR issues
const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function ChannelPredictionPage() {
  const [range, setRange] = useState(1000);
  const [frequency, setFrequency] = useState(25.0);
  const [depth, setDepth] = useState(-50);
  const [predictionData, setPredictionData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runPrediction = async () => {
    setIsLoading(true);
    try {
      // Generate synthetic recent measurements
      const recentMeasurements = Array.from({ length: 10 }, (_, i) => {
        const t = i * 10;
        const coherence = 8000 + Math.random() * 1000 - 500;
        const delaySpread = 0.002 + Math.random() * 0.0005 - 0.00025;
        const doppler = 5.0 + Math.random() * 2 - 1;
        const pathLoss = 60 + (range / 100) + Math.random() * 5;
        const snr = 18 - (range / 200) + Math.random() * 4 - 2;

        return {
          coherence_bandwidth_hz: coherence,
          delay_spread_s: delaySpread,
          doppler_shift_hz: doppler,
          path_loss_db: pathLoss,
          snr_db: snr,
        };
      });

      const response = await fetch('http://localhost:8000/api/v1/ml/channel/predict', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          recent_measurements: recentMeasurements,
        }),
      });

      if (!response.ok) {
        throw new Error('Prediction failed');
      }

      const data = await response.json();

      // Combine historical + prediction for visualization
      const fullTimeline = {
        historical: recentMeasurements,
        predicted: data.predicted_channel,
        confidence: data.confidence,
        recommendation: data.recommendation,
      };

      setPredictionData(fullTimeline);
    } catch (error) {
      console.error('Error running prediction:', error);
      alert('Error running prediction. Make sure the backend is running and ML models are available.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Underwater Channel Predictor (LSTM)</h1>
        <p className="text-muted-foreground">
          Predict future acoustic channel characteristics using deep learning for proactive link management.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Environment</CardTitle>
            <CardDescription>Configure channel conditions</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Range (m): {range}</Label>
              <Slider
                value={[range]}
                onValueChange={(value) => setRange(value[0])}
                min={100}
                max={5000}
                step={100}
              />
            </div>

            <div className="space-y-2">
              <Label>Frequency (kHz): {frequency.toFixed(1)}</Label>
              <Slider
                value={[frequency]}
                onValueChange={(value) => setFrequency(value[0])}
                min={10}
                max={100}
                step={0.5}
              />
            </div>

            <div className="space-y-2">
              <Label>Depth (m): {depth}</Label>
              <Slider
                value={[-depth]}
                onValueChange={(value) => setDepth(-value[0])}
                min={10}
                max={200}
                step={10}
              />
            </div>

            <Button onClick={runPrediction} disabled={isLoading} className="w-full">
              {isLoading ? 'Predicting...' : 'Predict Channel State'}
            </Button>

            {predictionData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Prediction Results</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between items-center">
                    <span className="text-muted-foreground">Confidence:</span>
                    <Badge variant={predictionData.confidence > 0.8 ? 'default' : 'secondary'}>
                      {(predictionData.confidence * 100).toFixed(1)}%
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Coherence BW:</span>
                    <span>{predictionData.predicted.coherence_bandwidth_hz.toFixed(0)} Hz</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Delay Spread:</span>
                    <span>{(predictionData.predicted.delay_spread_s * 1000).toFixed(2)} ms</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Doppler Shift:</span>
                    <span>{predictionData.predicted.doppler_shift_hz.toFixed(1)} Hz</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Path Loss:</span>
                    <span>{predictionData.predicted.path_loss_db.toFixed(1)} dB</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">SNR:</span>
                    <span>{predictionData.predicted.snr_db.toFixed(1)} dB</span>
                  </div>
                </div>

                <div className="pt-2 mt-2 border-t">
                  <p className="text-sm font-medium mb-1">Recommendation:</p>
                  <p className="text-xs text-muted-foreground">{predictionData.recommendation}</p>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {predictionData ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Coherence Bandwidth Prediction</CardTitle>
                  <CardDescription>Historical measurements (blue) vs ML prediction (red)</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: Array.from({ length: 10 }, (_, i) => i * 10),
                        y: predictionData.historical.map((m: any) => m.coherence_bandwidth_hz),
                        type: 'scatter',
                        mode: 'lines+markers',
                        name: 'Historical',
                        line: { color: '#3b82f6', width: 2 },
                        marker: { size: 6 },
                      },
                      {
                        x: [100],
                        y: [predictionData.predicted.coherence_bandwidth_hz],
                        type: 'scatter',
                        mode: 'markers',
                        name: 'ML Prediction',
                        marker: { color: '#ef4444', size: 12, symbol: 'star' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Coherence Bandwidth (Hz)' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>SNR Prediction</CardTitle>
                  <CardDescription>Signal-to-Noise Ratio trend and forecast</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: Array.from({ length: 10 }, (_, i) => i * 10),
                        y: predictionData.historical.map((m: any) => m.snr_db),
                        type: 'scatter',
                        mode: 'lines+markers',
                        name: 'Historical SNR',
                        line: { color: '#10b981', width: 2 },
                        marker: { size: 6 },
                      },
                      {
                        x: [100],
                        y: [predictionData.predicted.snr_db],
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Predicted SNR',
                        marker: { color: '#ef4444', size: 12, symbol: 'star' },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'SNR (dB)' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Doppler Shift & Path Loss</CardTitle>
                  <CardDescription>Environmental dynamics affecting link quality</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-2 gap-4">
                    <Plot
                      data={[
                        {
                          x: Array.from({ length: 10 }, (_, i) => i * 10),
                          y: predictionData.historical.map((m: any) => m.doppler_shift_hz),
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: 'Historical',
                          line: { color: '#8b5cf6', width: 2 },
                          marker: { size: 6 },
                        },
                        {
                          x: [100],
                          y: [predictionData.predicted.doppler_shift_hz],
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Predicted',
                          marker: { color: '#ef4444', size: 12, symbol: 'star' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Doppler Shift (Hz)' },
                        showlegend: false,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '250px' }}
                    />
                    <Plot
                      data={[
                        {
                          x: Array.from({ length: 10 }, (_, i) => i * 10),
                          y: predictionData.historical.map((m: any) => m.path_loss_db),
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: 'Historical',
                          line: { color: '#f59e0b', width: 2 },
                          marker: { size: 6 },
                        },
                        {
                          x: [100],
                          y: [predictionData.predicted.path_loss_db],
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Predicted',
                          marker: { color: '#ef4444', size: 12, symbol: 'star' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Path Loss (dB)' },
                        showlegend: false,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '250px' }}
                    />
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground space-y-4">
                  <h3 className="text-lg font-semibold">Channel Prediction Demo</h3>
                  <p>Configure environment parameters and click &quot;Predict Channel State&quot; to see ML-powered predictions.</p>
                  <div className="text-sm space-y-2 max-w-md mx-auto text-left">
                    <p className="font-medium">Model Architecture:</p>
                    <ul className="list-disc list-inside space-y-1">
                      <li>2-layer LSTM with 128 units each</li>
                      <li>Input: 10 time steps of channel measurements</li>
                      <li>Output: Predicted channel state</li>
                      <li>Features: Coherence BW, Delay Spread, Doppler, Path Loss, SNR</li>
                    </ul>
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
