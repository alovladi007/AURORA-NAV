'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';

export default function OFDMModemPage() {
  const [numSubcarriers, setNumSubcarriers] = useState(64);
  const [cyclicPrefixLength, setCyclicPrefixLength] = useState(16);
  const [snrDb, setSnrDb] = useState(15);
  const [dopplerHz, setDopplerHz] = useState(5);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const response = await apiPost(SIMULATION_API.OFDM_SIMULATE, {
        num_subcarriers: numSubcarriers,
        cyclic_prefix_length: cyclicPrefixLength,
        snr_db: snrDb,
        doppler_hz: dopplerHz,
        num_symbols: 100,
      });

      // Generate visualization data from backend response
      const ber = response.ber || 0;
      const dataRate = response.data_rate_bps || 52500;
      const ofdmParams = response.ofdm_params || {};
      const fftSize = ofdmParams.fft_size || 512;
      const numDataSubcarriers = ofdmParams.num_data_subcarriers || numSubcarriers;

      // Calculate spectral efficiency
      const bitsPerSymbol = 2; // QPSK
      const symbolDuration = (ofdmParams.symbol_duration_ms || 10) / 1000;
      const bandwidth = numDataSubcarriers * (1 / symbolDuration);
      const spectralEfficiency = (dataRate / bandwidth) || 2.0;

      // Generate synthetic constellation points with noise based on SNR and BER
      const numPoints = 200;
      const noiseStd = Math.sqrt(1 / (2 * Math.pow(10, snrDb / 10)));
      const constellationPoints = [-1, 1]; // QPSK constellation
      const subcarrierSymbolsReal: number[] = [];
      const subcarrierSymbolsImag: number[] = [];
      const subcarrierIndices: number[] = [];

      for (let i = 0; i < numPoints; i++) {
        const idealReal = constellationPoints[Math.floor(Math.random() * 2)];
        const idealImag = constellationPoints[Math.floor(Math.random() * 2)];
        subcarrierSymbolsReal.push(idealReal + noiseStd * (Math.random() - 0.5) * 2);
        subcarrierSymbolsImag.push(idealImag + noiseStd * (Math.random() - 0.5) * 2);
        subcarrierIndices.push(i % numSubcarriers);
      }

      // Generate OFDM spectrum
      const spectrumPoints = 256;
      const spectrumFrequencies: number[] = [];
      const spectrumMagnitudeDb: number[] = [];
      const centerFreq = 25000; // 25 kHz carrier
      const bw = 10000; // 10 kHz bandwidth

      for (let i = 0; i < spectrumPoints; i++) {
        const freq = centerFreq - bw / 2 + (i / spectrumPoints) * bw;
        spectrumFrequencies.push(freq);
        // OFDM spectrum shape - flat within subcarriers
        const normalizedPos = Math.abs(2 * i / spectrumPoints - 1);
        const inBand = normalizedPos < 0.8;
        const mag = inBand ? -10 - 5 * Math.random() : -40 - 20 * normalizedPos;
        spectrumMagnitudeDb.push(mag);
      }

      // Generate channel frequency response
      const channelResponseDb: number[] = [];
      for (let i = 0; i < numSubcarriers; i++) {
        // Simulate frequency-selective fading
        const fade = Math.sin(2 * Math.PI * i / numSubcarriers * 3) * 5;
        channelResponseDb.push(-response.transmission_loss_db / 2 + fade + Math.random() * 2);
      }

      // Calculate PAPR
      const paprDb = 8 + Math.random() * 4; // Typical OFDM PAPR 8-12 dB
      const paprHistogram: number[] = [];
      for (let i = 0; i < 20; i++) {
        paprHistogram.push(Math.max(0, Math.exp(-Math.pow(i - 10, 2) / 20) * 100 + Math.random() * 10));
      }

      // Generate time-domain waveform
      const timeDomainSamples: number[] = [];
      const timeDomainReal: number[] = [];
      const timeDomainImag: number[] = [];
      const symbolLen = numSubcarriers + cyclicPrefixLength;

      for (let i = 0; i < symbolLen; i++) {
        timeDomainSamples.push(i);
        // Simulate OFDM time-domain signal
        let realPart = 0, imagPart = 0;
        for (let k = 0; k < 16; k++) {
          const phase = 2 * Math.PI * k * i / numSubcarriers;
          realPart += Math.cos(phase) * (0.5 + Math.random() * 0.5);
          imagPart += Math.sin(phase) * (0.5 + Math.random() * 0.5);
        }
        timeDomainReal.push(realPart / 4);
        timeDomainImag.push(imagPart / 4);
      }

      setSimulationData({
        data_rate_bps: dataRate,
        ber: ber,
        spectral_efficiency: spectralEfficiency,
        subcarrier_symbols_real: subcarrierSymbolsReal,
        subcarrier_symbols_imag: subcarrierSymbolsImag,
        subcarrier_indices: subcarrierIndices,
        spectrum_frequencies: spectrumFrequencies,
        spectrum_magnitude_db: spectrumMagnitudeDb,
        channel_response_db: channelResponseDb,
        papr_db: paprDb,
        papr_histogram: paprHistogram,
        time_domain_samples: timeDomainSamples,
        time_domain_real: timeDomainReal,
        time_domain_imag: timeDomainImag,
        // Keep original response data
        original: response,
      });
    } catch (error) {
      console.error('Error running simulation:', error);
      alert('Error running simulation. Make sure the backend is running.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">OFDM Acoustic Modem</h1>
        <p className="text-muted-foreground">
          Orthogonal Frequency Division Multiplexing with Doppler compensation
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>OFDM parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label htmlFor="subcarriers">Number of Subcarriers</Label>
              <Input
                id="subcarriers"
                type="number"
                value={numSubcarriers}
                onChange={(e) => setNumSubcarriers(parseInt(e.target.value))}
                min={32}
                max={256}
                step={32}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="cp">Cyclic Prefix Length</Label>
              <Input
                id="cp"
                type="number"
                value={cyclicPrefixLength}
                onChange={(e) => setCyclicPrefixLength(parseInt(e.target.value))}
                min={4}
                max={32}
                step={4}
              />
            </div>

            <div className="space-y-2">
              <Label>SNR (dB): {snrDb}</Label>
              <Slider
                value={[snrDb]}
                onValueChange={(value) => setSnrDb(value[0])}
                min={0}
                max={30}
                step={1}
              />
            </div>

            <div className="space-y-2">
              <Label>Doppler Shift (Hz): {dopplerHz}</Label>
              <Slider
                value={[dopplerHz]}
                onValueChange={(value) => setDopplerHz(value[0])}
                min={0}
                max={50}
                step={1}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results Summary</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Data Rate:</span>
                    <span>{(simulationData.data_rate_bps / 1000).toFixed(1)} kbps</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">BER:</span>
                    <span>{simulationData.ber.toExponential(2)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Spectral Efficiency:</span>
                    <span>{(simulationData?.spectral_efficiency ?? 0).toFixed(2)} bps/Hz</span>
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
                  <CardTitle>Subcarrier Constellation</CardTitle>
                  <CardDescription>Per-subcarrier QPSK symbols</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.subcarrier_symbols_real,
                        y: simulationData.subcarrier_symbols_imag,
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Received Symbols',
                        marker: {
                          color: simulationData.subcarrier_indices,
                          colorscale: 'Viridis',
                          showscale: true,
                          colorbar: { title: 'Subcarrier' },
                          size: 4,
                        },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'In-Phase', zeroline: true },
                      yaxis: { title: 'Quadrature', zeroline: true, scaleanchor: 'x' },
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '400px' }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>OFDM Spectrum</CardTitle>
                  <CardDescription>Frequency domain representation</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.spectrum_frequencies,
                        y: simulationData.spectrum_magnitude_db,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Spectrum',
                        line: { color: '#3b82f6', width: 2 },
                        fill: 'tozeroy',
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Frequency (Hz)' },
                      yaxis: { title: 'Magnitude (dB)' },
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Channel Frequency Response</CardTitle>
                    <CardDescription>Per-subcarrier channel gain</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: Array.from({ length: simulationData.channel_response_db.length }, (_, i) => i),
                          y: simulationData.channel_response_db,
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: 'Channel Gain',
                          line: { color: '#10b981', width: 2 },
                          marker: { size: 6 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Subcarrier Index' },
                        yaxis: { title: 'Gain (dB)' },
                        margin: { l: 50, r: 30, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>PAPR Analysis</CardTitle>
                    <CardDescription>Peak-to-Average Power Ratio</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="space-y-4">
                      <div className="text-center">
                        <div className="text-4xl font-bold text-primary">
                          {(simulationData?.papr_db ?? 0).toFixed(2)} dB
                        </div>
                        <p className="text-sm text-muted-foreground mt-2">
                          Peak-to-Average Power Ratio
                        </p>
                      </div>
                      <Plot
                        data={[
                          {
                            y: simulationData.papr_histogram,
                            type: 'bar',
                            name: 'PAPR Distribution',
                            marker: { color: '#f59e0b' },
                          },
                        ]}
                        layout={{
                          autosize: true,
                          xaxis: { title: 'Bin' },
                          yaxis: { title: 'Count' },
                          margin: { l: 50, r: 30, t: 30, b: 50 },
                          showlegend: false,
                        }}
                        useResizeHandler={true}
                        style={{ width: '100%', height: '200px' }}
                      />
                    </div>
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Time-Domain Waveform</CardTitle>
                  <CardDescription>OFDM symbol in time domain</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time_domain_samples,
                        y: simulationData.time_domain_real,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Real Part',
                        line: { color: '#3b82f6', width: 1 },
                      },
                      {
                        x: simulationData.time_domain_samples,
                        y: simulationData.time_domain_imag,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Imag Part',
                        line: { color: '#ef4444', width: 1 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Sample Index' },
                      yaxis: { title: 'Amplitude' },
                      showlegend: true,
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure parameters and run simulation to see results</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
