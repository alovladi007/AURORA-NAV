'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { apiPost, SIMULATION_API, handleAPIError } from '@/lib/api-config';

type WaveformType = 'dsss' | 'fhss' | 'chirp';

export default function LPIPage() {
  const [waveformType, setWaveformType] = useState<WaveformType>('dsss');
  const [spreadingFactor, setSpreadingFactor] = useState(10);
  const [duration, setDuration] = useState(1);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const waveformSpecs = {
    dsss: { name: 'Direct Sequence Spread Spectrum', processingGain: spreadingFactor },
    fhss: { name: 'Frequency Hopping Spread Spectrum', numHops: spreadingFactor },
    chirp: { name: 'Linear Frequency Modulation Chirp', bandwidth: spreadingFactor * 100 },
  };

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const config = {
        waveform_type: waveformType,
        spreading_factor: spreadingFactor,
        duration: duration,
        sample_rate: 10000,
      };

      const response = await apiPost(SIMULATION_API.LPI, config);

      // Parse backend response
      const sampleRate = response.sample_rate || 10000;
      const signal = response.signal || [];
      const spectrum = response.spectrum || [];
      const lpiMetrics = response.metrics || {
        processingGain: 0,
        detectionProbability: 0,
        powerSpectralDensity: 0,
      };

      const numSamples = signal.length;
      const time = Array.from({ length: numSamples }, (_, i) => i / sampleRate);

      setSimulationData({
        time: time.slice(0, Math.min(2000, numSamples)),
        signal: signal.slice(0, Math.min(2000, numSamples)),
        freqAxis: response.freq_axis || Array.from({ length: spectrum.length }, (_, i) => (i / spectrum.length) * sampleRate),
        spectrum,
        lpiMetrics,
        spec: waveformSpecs[waveformType],
      });
    } catch (error) {
      console.error('Error:', error);
      alert(`Simulation error: ${handleAPIError(error)}`);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Low Probability of Intercept (LPI) Waveforms</h1>
        <p className="text-muted-foreground">
          Covert communication waveforms that spread signal energy to avoid detection and interception.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set LPI parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Waveform Type</Label>
              <Select value={waveformType} onValueChange={(v) => setWaveformType(v as WaveformType)}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="dsss">DSSS</SelectItem>
                  <SelectItem value="fhss">FHSS</SelectItem>
                  <SelectItem value="chirp">LFM Chirp</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label>
                {waveformType === 'dsss' ? 'Spreading Factor' :
                 waveformType === 'fhss' ? 'Number of Hops' : 'Bandwidth (×100 Hz)'}: {spreadingFactor}
              </Label>
              <Slider
                value={[spreadingFactor]}
                onValueChange={(v) => setSpreadingFactor(v[0])}
                min={5}
                max={50}
                step={5}
              />
            </div>

            <div className="space-y-2">
              <Label>Duration (s): {duration}</Label>
              <Slider
                value={[duration]}
                onValueChange={(v) => setDuration(v[0])}
                min={1}
                max={5}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Generate LPI Waveform'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">LPI Metrics</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Processing Gain:</span>
                    <Badge variant="default">
                      {(simulationData?.lpiMetrics?.processingGain ?? 0).toFixed(1)} dB
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Detection Prob:</span>
                    <Badge variant="secondary">
                      {(simulationData.lpiMetrics.detectionProbability * 100).toFixed(2)}%
                    </Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">PSD Reduction:</span>
                    <span>{(simulationData?.lpiMetrics?.powerSpectralDensity ?? 0).toFixed(1)} dB</span>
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
                  <CardTitle>Waveform Time Series</CardTitle>
                  <CardDescription>{simulationData.spec.name}</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time.map((t: number) => t * 1000),
                        y: simulationData.signal,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'LPI Signal',
                        line: { color: '#8b5cf6', width: 1 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (ms)' },
                      yaxis: { title: 'Amplitude' },
                      showlegend: false,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Power Spectral Density</CardTitle>
                  <CardDescription>Spread spectrum energy distribution</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.freqAxis,
                        y: simulationData.spectrum.map((s: number) => 10 * Math.log10(s + 1e-10)),
                        type: 'scatter',
                        mode: 'lines',
                        name: 'PSD',
                        line: { color: '#10b981', width: 2 },
                        fill: 'tozeroy',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Frequency (Hz)' },
                      yaxis: { title: 'Power (dB)' },
                      showlegend: false,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '350px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>LPI Waveform Comparison</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b">
                          <th className="text-left p-2">Waveform</th>
                          <th className="text-right p-2">Covertness</th>
                          <th className="text-right p-2">Jam Resistance</th>
                          <th className="text-right p-2">Complexity</th>
                          <th className="text-right p-2">Use Case</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr className="border-b">
                          <td className="p-2">DSSS</td>
                          <td className="text-right p-2">High</td>
                          <td className="text-right p-2">Very High</td>
                          <td className="text-right p-2">Medium</td>
                          <td className="text-right p-2">GPS, CDMA</td>
                        </tr>
                        <tr className="border-b">
                          <td className="p-2">FHSS</td>
                          <td className="text-right p-2">Very High</td>
                          <td className="text-right p-2">High</td>
                          <td className="text-right p-2">High</td>
                          <td className="text-right p-2">Military, Bluetooth</td>
                        </tr>
                        <tr>
                          <td className="p-2">Chirp</td>
                          <td className="text-right p-2">Medium</td>
                          <td className="text-right p-2">Medium</td>
                          <td className="text-right p-2">Low</td>
                          <td className="text-right p-2">Radar, Sonar</td>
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
                  <p>Select waveform type and generate LPI signal</p>
                  <p className="text-sm mt-2">
                    LPI waveforms reduce detectability by spreading signal energy across time/frequency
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
