'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Badge } from '@/components/ui/badge';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function DopplerPage() {
  const [carrierFreq, setCarrierFreq] = useState(25);
  const [relativeVelocity, setRelativeVelocity] = useState(2);
  const [duration, setDuration] = useState(10);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = () => {
    setIsLoading(true);
    try {
      const soundSpeed = 1500; // m/s underwater
      const fc = carrierFreq * 1000; // Convert to Hz

      // Calculate Doppler shift
      const dopplerShift = (relativeVelocity / soundSpeed) * fc;

      // Generate time series
      const sampleRate = 10000; // 10 kHz
      const numSamples = duration * sampleRate;
      const time = Array.from({ length: numSamples }, (_, i) => i / sampleRate);

      // Transmitted signal
      const txSignal = time.map((t) => Math.sin(2 * Math.PI * fc * t));

      // Received signal with Doppler shift
      const rxFreq = fc + dopplerShift;
      const rxSignal = time.map((t) => Math.sin(2 * Math.PI * rxFreq * t));

      // Frequency spectrum
      const fftSize = 1024;
      const freqBins = Array.from({ length: fftSize / 2 }, (_, i) =>
        (i / fftSize) * sampleRate
      );

      // Simplified spectrum (showing peaks)
      const txSpectrum = freqBins.map((f) =>
        Math.exp(-Math.pow((f - fc) / 100, 2))
      );
      const rxSpectrum = freqBins.map((f) =>
        Math.exp(-Math.pow((f - rxFreq) / 100, 2))
      );

      // Calculate range rate
      const rangeRate = relativeVelocity;
      const rangeChange = rangeRate * duration;

      setSimulationData({
        time: time.slice(0, 1000), // Show first 0.1s
        txSignal: txSignal.slice(0, 1000),
        rxSignal: rxSignal.slice(0, 1000),
        freqBins,
        txSpectrum,
        rxSpectrum,
        metrics: {
          carrierFreq: fc,
          dopplerShift,
          rxFreq,
          relativeVelocity,
          rangeRate,
          rangeChange,
          soundSpeed,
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
        <h1 className="text-3xl font-bold">Doppler Effect Analysis</h1>
        <p className="text-muted-foreground">
          Analyze frequency shifts in underwater acoustic signals due to relative motion between transmitter and receiver.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set Doppler parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Carrier Frequency (kHz): {carrierFreq}</Label>
              <Slider
                value={[carrierFreq]}
                onValueChange={(v) => setCarrierFreq(v[0])}
                min={10}
                max={100}
                step={5}
              />
            </div>

            <div className="space-y-2">
              <Label>Relative Velocity (m/s): {relativeVelocity.toFixed(1)}</Label>
              <Slider
                value={[relativeVelocity * 10]}
                onValueChange={(v) => setRelativeVelocity(v[0] / 10)}
                min={-50}
                max={50}
                step={1}
              />
              <p className="text-xs text-muted-foreground">
                {relativeVelocity > 0 ? 'Approaching' : relativeVelocity < 0 ? 'Receding' : 'Stationary'}
              </p>
            </div>

            <div className="space-y-2">
              <Label>Duration (s): {duration}</Label>
              <Slider
                value={[duration]}
                onValueChange={(v) => setDuration(v[0])}
                min={1}
                max={30}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Simulate Doppler Effect'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Doppler Shift:</span>
                    <Badge variant={Math.abs(simulationData.metrics.dopplerShift) > 10 ? 'destructive' : 'default'}>
                      {simulationData.metrics.dopplerShift > 0 ? '+' : ''}
                      {simulationData.metrics.dopplerShift.toFixed(2)} Hz
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">RX Frequency:</span>
                    <span>{(simulationData.metrics.rxFreq / 1000).toFixed(3)} kHz</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Range Change:</span>
                    <span>{simulationData.metrics.rangeChange.toFixed(1)} m</span>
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
                  <CardTitle>Time Domain Signals</CardTitle>
                  <CardDescription>Transmitted vs Received waveforms</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time.map((t: number) => t * 1000),
                        y: simulationData.txSignal,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'TX Signal',
                        line: { color: '#3b82f6', width: 1 },
                      },
                      {
                        x: simulationData.time.map((t: number) => t * 1000),
                        y: simulationData.rxSignal,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'RX Signal (Doppler Shifted)',
                        line: { color: '#ef4444', width: 1 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (ms)' },
                      yaxis: { title: 'Amplitude' },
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
                  <CardTitle>Frequency Spectrum</CardTitle>
                  <CardDescription>Frequency shift visualization</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.freqBins.map((f: number) => f / 1000),
                        y: simulationData.txSpectrum,
                        type: 'scatter',
                        mode: 'lines',
                        name: `TX @ ${(simulationData.metrics.carrierFreq / 1000).toFixed(1)} kHz`,
                        line: { color: '#3b82f6', width: 2 },
                        fill: 'tozeroy',
                      },
                      {
                        x: simulationData.freqBins.map((f: number) => f / 1000),
                        y: simulationData.rxSpectrum,
                        type: 'scatter',
                        mode: 'lines',
                        name: `RX @ ${(simulationData.metrics.rxFreq / 1000).toFixed(1)} kHz`,
                        line: { color: '#ef4444', width: 2 },
                        fill: 'tozeroy',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Frequency (kHz)', range: [carrierFreq - 1, carrierFreq + 1] },
                      yaxis: { title: 'Magnitude' },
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
                  <CardTitle>Doppler Effect Formula</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="bg-muted p-4 rounded-lg font-mono text-sm">
                    f_rx = f_tx × (1 + v/c)<br/>
                    Δf = f_tx × (v/c)<br/><br/>
                    Where:<br/>
                    • v = relative velocity ({relativeVelocity.toFixed(1)} m/s)<br/>
                    • c = sound speed (1500 m/s)<br/>
                    • f_tx = {(simulationData.metrics.carrierFreq / 1000).toFixed(1)} kHz<br/>
                    • Δf = {simulationData.metrics.dopplerShift.toFixed(2)} Hz
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and simulate Doppler effect</p>
                  <p className="text-sm mt-2">
                    Critical for compensating frequency shifts in mobile acoustic communications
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
