'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Slider } from '@/components/ui/slider';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function ModulationBERPage() {
  const [modulationType, setModulationType] = useState('QPSK');
  const [snrDb, setSnrDb] = useState(10);
  const [numSymbols, setNumSymbols] = useState(1000);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/communications/modulation/simulate', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          modulation_type: modulationType,
          snr_db: snrDb,
          num_symbols: numSymbols,
        }),
      });

      if (!response.ok) {
        throw new Error('Simulation failed');
      }

      const data = await response.json();
      setSimulationData(data);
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
        <h1 className="text-3xl font-bold">Modulation & BER Analysis</h1>
        <p className="text-muted-foreground">
          Visualize constellation diagrams and analyze bit error rates
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Modulation parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Modulation Type</Label>
              <Select value={modulationType} onValueChange={setModulationType}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="BPSK">BPSK</SelectItem>
                  <SelectItem value="QPSK">QPSK</SelectItem>
                  <SelectItem value="PSK8">8-PSK</SelectItem>
                  <SelectItem value="QAM16">16-QAM</SelectItem>
                  <SelectItem value="QAM64">64-QAM</SelectItem>
                  <SelectItem value="QAM256">256-QAM</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label>SNR (dB): {snrDb}</Label>
              <Slider
                value={[snrDb]}
                onValueChange={(value) => setSnrDb(value[0])}
                min={-5}
                max={30}
                step={1}
              />
            </div>

            <div className="space-y-2">
              <Label>Number of Symbols: {numSymbols}</Label>
              <Slider
                value={[Math.log10(numSymbols)]}
                onValueChange={(value) => setNumSymbols(Math.round(10 ** value[0]))}
                min={2}
                max={4}
                step={0.1}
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
                    <span className="text-muted-foreground">Modulation:</span>
                    <span>{simulationData.modulation_info.name}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Bits/Symbol:</span>
                    <span>{simulationData.modulation_info.bits_per_symbol}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">SNR:</span>
                    <span>{simulationData.snr_db.toFixed(1)} dB</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">BER:</span>
                    <span>{simulationData.ber.toExponential(2)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Theoretical BER:</span>
                    <span>{simulationData.theoretical_ber.toExponential(2)}</span>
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
                  <CardTitle>Constellation Diagram</CardTitle>
                  <CardDescription>Transmitted and received symbols</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.tx_symbols_real,
                        y: simulationData.tx_symbols_imag,
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Transmitted',
                        marker: { color: '#10b981', size: 8, symbol: 'circle', opacity: 0.6 },
                      },
                      {
                        x: simulationData.rx_symbols_real,
                        y: simulationData.rx_symbols_imag,
                        type: 'scatter',
                        mode: 'markers',
                        name: 'Received',
                        marker: { color: '#3b82f6', size: 4, symbol: 'circle', opacity: 0.3 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'In-Phase', zeroline: true },
                      yaxis: { title: 'Quadrature', zeroline: true, scaleanchor: 'x' },
                      showlegend: true,
                      margin: { l: 50, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '500px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>BER vs SNR Curve</CardTitle>
                    <CardDescription>Theoretical performance</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.ber_curve.snr_db,
                          y: simulationData.ber_curve.theoretical_ber,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'Theoretical',
                          line: { color: '#3b82f6', width: 2 },
                        },
                        {
                          x: [snrDb],
                          y: [simulationData.ber],
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Simulated',
                          marker: { color: '#ef4444', size: 12, symbol: 'circle' },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'SNR (dB)' },
                        yaxis: { title: 'BER', type: 'log' },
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
                    <CardTitle>Symbol Error Rate</CardTitle>
                    <CardDescription>Errors across constellation</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.error_symbols_real,
                          y: simulationData.error_symbols_imag,
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Errors',
                          marker: { color: '#ef4444', size: 6, symbol: 'x' },
                        },
                        {
                          x: simulationData.tx_symbols_real.slice(0, 100),
                          y: simulationData.tx_symbols_imag.slice(0, 100),
                          type: 'scatter',
                          mode: 'markers',
                          name: 'Reference',
                          marker: { color: '#10b981', size: 8, symbol: 'circle', opacity: 0.3 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'In-Phase', zeroline: true },
                        yaxis: { title: 'Quadrature', zeroline: true, scaleanchor: 'x' },
                        showlegend: true,
                        margin: { l: 50, r: 30, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '350px' }}
                    />
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Eye Diagram</CardTitle>
                  <CardDescription>Time-domain signal quality</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.eye_diagram.time,
                        y: simulationData.eye_diagram.amplitude,
                        type: 'scatter',
                        mode: 'lines',
                        line: { color: '#3b82f6', width: 1 },
                        showlegend: false,
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (symbol periods)' },
                      yaxis: { title: 'Amplitude' },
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
