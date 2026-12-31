'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';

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
        // Two equal-power arrivals, direct and surface reflected. An illustrative
        // moving receiver changes horizontal range at about 0.3 m/s.
        const t = i / 10;
        const separation = range + 0.3 * t + 0.02 * Math.sin(2 * Math.PI * t);
        const delaySpread = (Math.hypot(separation, 2 * depth) - separation) / (2 * 1500);
        const coherence = 1 / (5 * delaySpread);
        const doppler =
          (-(0.3 + 0.04 * Math.PI * Math.cos(2 * Math.PI * t)) * frequency * 1000) / 1500;
        const pathLoss = 20 * Math.log10(separation);
        const snr = 78 - pathLoss;

        return {
          coherence_bandwidth_hz: coherence,
          delay_spread_s: delaySpread,
          doppler_shift_hz: doppler,
          path_loss_db: pathLoss,
          snr_db: snr,
        };
      });

      const data = await apiPost(SIMULATION_API.ML_CHANNEL_PREDICT, {
        recent_measurements: recentMeasurements,
      });

      // Combine historical + prediction for visualization
      const fullTimeline = {
        historical: recentMeasurements,
        predicted: data.predicted_channel,
        model_status: data.model_status,
        forecastTime: 0.9 + data.predicted_channel.prediction_horizon_s,
        recommendation: data.recommendation,
      };

      setPredictionData(fullTimeline);
    } catch (error) {
      console.error('Error running prediction:', error);
      alert('Error running prediction. Check the input values and the API connection.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Acoustic channel prediction</h1>
        <p className="text-muted-foreground">
          Explore a synthetic two-path channel. Both endpoints share a depth. The example assumes
          sound speed of 1,500 m/s and no absorption.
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
                <h3 className="font-semibold">Prediction results</h3>
                <Badge variant="secondary">
                  {predictionData.model_status === 'ml' ? 'Neural model' : 'Weighted persistence'}
                </Badge>
                <p className="text-sm">
                  Forecast at {predictionData.forecastTime.toFixed(1)} s. The synthetic SNR equals a
                  fixed 78 dB source-to-noise difference minus spreading loss.
                </p>
                <div className="text-sm space-y-1">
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
                  <CardDescription>
                    Historical measurements (blue) vs estimate (red)
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: Array.from({ length: 10 }, (_, i) => i / 10),
                        y: predictionData.historical.map((m: any) => m.coherence_bandwidth_hz),
                        type: 'scatter',
                        mode: 'lines+markers',
                        name: 'Historical',
                        line: { color: '#3b82f6', width: 2 },
                        marker: { size: 6 },
                      },
                      {
                        x: [predictionData.forecastTime],
                        y: [predictionData.predicted.coherence_bandwidth_hz],
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Forecast',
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
                        x: Array.from({ length: 10 }, (_, i) => i / 10),
                        y: predictionData.historical.map((m: any) => m.snr_db),
                        type: 'scatter',
                        mode: 'lines+markers',
                        name: 'Historical SNR',
                        line: { color: '#10b981', width: 2 },
                        marker: { size: 6 },
                      },
                      {
                        x: [predictionData.forecastTime],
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
                          x: Array.from({ length: 10 }, (_, i) => i / 10),
                          y: predictionData.historical.map((m: any) => m.doppler_shift_hz),
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: 'Historical',
                          line: { color: '#8b5cf6', width: 2 },
                          marker: { size: 6 },
                        },
                        {
                          x: [predictionData.forecastTime],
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
                          x: Array.from({ length: 10 }, (_, i) => i / 10),
                          y: predictionData.historical.map((m: any) => m.path_loss_db),
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: 'Historical',
                          line: { color: '#f59e0b', width: 2 },
                          marker: { size: 6 },
                        },
                        {
                          x: [predictionData.forecastTime],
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
                  <h3 className="text-lg font-semibold">Channel Prediction Simulation</h3>
                  <p className="max-w-md mx-auto">
                    The example samples a synthetic direct path and surface echo every 0.1 seconds.
                    In baseline mode the last three samples receive weights of 20%, 30% and 50%.
                    Change one input at a time to compare the resulting half-second forecast.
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
