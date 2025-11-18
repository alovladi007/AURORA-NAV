'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import { AlertCircle, CheckCircle2 } from 'lucide-react';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

export default function LinkBudgetPage() {
  const [linkType, setLinkType] = useState('acoustic');
  const [range, setRange] = useState(1000);
  const [frequency, setFrequency] = useState(25);
  const [transmitPower, setTransmitPower] = useState(185);
  const [linkBudget, setLinkBudget] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const computeLinkBudget = async () => {
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/communications/link-budget/compute', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          link_domain: linkType,
          range_m: linkType === 'acoustic' ? range : range * 1000, // km for RF/optical
          frequency_khz: linkType === 'acoustic' ? frequency : frequency * 1000, // GHz for RF
          tx_power_db: transmitPower,
          bandwidth_hz: 10000,
        }),
      });

      if (!response.ok) {
        throw new Error('Computation failed');
      }

      const data = await response.json();
      setLinkBudget(data);
    } catch (error) {
      console.error('Error computing link budget:', error);
      alert('Error computing link budget. Make sure the backend is running.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Link Budget Calculator</h1>
        <p className="text-muted-foreground">
          Compute link budget for acoustic, optical, and RF communications
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Link parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Link Type</Label>
              <Select value={linkType} onValueChange={setLinkType}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="acoustic">Acoustic (Underwater)</SelectItem>
                  <SelectItem value="optical">Optical (Underwater)</SelectItem>
                  <SelectItem value="rf">RF (Satellite/Surface)</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label htmlFor="range">
                Range ({linkType === 'acoustic' ? 'm' : 'km'})
              </Label>
              <Input
                id="range"
                type="number"
                value={range}
                onChange={(e) => setRange(parseFloat(e.target.value))}
                min={linkType === 'acoustic' ? 10 : 1}
                max={linkType === 'acoustic' ? 10000 : 1000}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="frequency">
                Frequency ({linkType === 'acoustic' ? 'kHz' : linkType === 'optical' ? 'THz' : 'GHz'})
              </Label>
              <Input
                id="frequency"
                type="number"
                value={frequency}
                onChange={(e) => setFrequency(parseFloat(e.target.value))}
                min={linkType === 'acoustic' ? 10 : linkType === 'optical' ? 100 : 1}
                max={linkType === 'acoustic' ? 100 : linkType === 'optical' ? 500 : 30}
                step={linkType === 'acoustic' ? 5 : 1}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="txPower">
                Transmit Power (dB re 1 {linkType === 'acoustic' ? 'μPa @ 1m' : 'W'})
              </Label>
              <Input
                id="txPower"
                type="number"
                value={transmitPower}
                onChange={(e) => setTransmitPower(parseFloat(e.target.value))}
                min={linkType === 'acoustic' ? 170 : 0}
                max={linkType === 'acoustic' ? 220 : 60}
              />
            </div>

            <Button onClick={computeLinkBudget} disabled={isLoading} className="w-full">
              {isLoading ? 'Computing...' : 'Compute Link Budget'}
            </Button>

            {linkBudget && (
              <div className="pt-4 border-t space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold">Link Status</h3>
                  {linkBudget.link_margin_db > 0 ? (
                    <Badge className="bg-green-500">
                      <CheckCircle2 className="mr-1 h-3 w-3" />
                      Viable
                    </Badge>
                  ) : (
                    <Badge variant="destructive">
                      <AlertCircle className="mr-1 h-3 w-3" />
                      Not Viable
                    </Badge>
                  )}
                </div>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">SNR:</span>
                    <span className="font-medium">{linkBudget.snr_db.toFixed(1)} dB</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Link Margin:</span>
                    <span className={`font-medium ${linkBudget.link_margin_db > 0 ? 'text-green-600' : 'text-red-600'}`}>
                      {linkBudget.link_margin_db.toFixed(1)} dB
                    </span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2 space-y-4">
          {linkBudget ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Link Budget Breakdown</CardTitle>
                  <CardDescription>Power levels throughout the link</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Transmit Power</div>
                        <div className="text-2xl font-bold text-blue-600">
                          {linkBudget.tx_power_db.toFixed(1)} dB
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Path Loss</div>
                        <div className="text-2xl font-bold text-red-600">
                          -{linkBudget.path_loss_db.toFixed(1)} dB
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Receive Power</div>
                        <div className="text-2xl font-bold text-green-600">
                          {linkBudget.rx_power_db.toFixed(1)} dB
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Noise Power</div>
                        <div className="text-2xl font-bold text-orange-600">
                          {linkBudget.noise_power_db.toFixed(1)} dB
                        </div>
                      </div>
                    </div>

                    <div className="pt-4 border-t">
                      <Plot
                        data={[
                          {
                            type: 'waterfall',
                            orientation: 'v',
                            measure: ['relative', 'relative', 'relative', 'total'],
                            x: ['TX Power', 'Path Loss', 'Noise', 'SNR'],
                            y: [
                              linkBudget.tx_power_db,
                              -linkBudget.path_loss_db,
                              -linkBudget.noise_power_db,
                              linkBudget.snr_db,
                            ],
                            text: [
                              `${linkBudget.tx_power_db.toFixed(1)} dB`,
                              `-${linkBudget.path_loss_db.toFixed(1)} dB`,
                              `-${linkBudget.noise_power_db.toFixed(1)} dB`,
                              `${linkBudget.snr_db.toFixed(1)} dB`,
                            ],
                            textposition: 'outside',
                            connector: { line: { color: 'rgb(63, 63, 63)' } },
                          },
                        ]}
                        layout={{
                          autosize: true,
                          yaxis: { title: 'Power (dB)' },
                          margin: { l: 50, r: 30, t: 30, b: 80 },
                        }}
                        useResizeHandler={true}
                        style={{ width: '100%', height: '300px' }}
                      />
                    </div>
                  </div>
                </CardContent>
              </Card>

              {linkType === 'acoustic' && linkBudget.frequency_response && (
                <Card>
                  <CardHeader>
                    <CardTitle>Frequency Response</CardTitle>
                    <CardDescription>Attenuation vs frequency</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: linkBudget.frequency_response.frequencies,
                          y: linkBudget.frequency_response.attenuation_db,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'Attenuation',
                          line: { color: '#ef4444', width: 2 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Frequency (kHz)', type: 'log' },
                        yaxis: { title: 'Attenuation (dB)' },
                        margin: { l: 50, r: 30, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '300px' }}
                    />
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardHeader>
                  <CardTitle>Link Parameters Summary</CardTitle>
                  <CardDescription>Complete link analysis</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                    <div className="space-y-1">
                      <div className="text-xs text-muted-foreground">Range</div>
                      <div className="font-medium">
                        {linkType === 'acoustic' ? range + ' m' : range + ' km'}
                      </div>
                    </div>
                    <div className="space-y-1">
                      <div className="text-xs text-muted-foreground">Frequency</div>
                      <div className="font-medium">
                        {linkType === 'acoustic' ? frequency + ' kHz' : frequency + ' GHz'}
                      </div>
                    </div>
                    <div className="space-y-1">
                      <div className="text-xs text-muted-foreground">Spreading Loss</div>
                      <div className="font-medium">{linkBudget.spreading_loss_db?.toFixed(1)} dB</div>
                    </div>
                    <div className="space-y-1">
                      <div className="text-xs text-muted-foreground">Absorption Loss</div>
                      <div className="font-medium">{linkBudget.absorption_loss_db?.toFixed(1)} dB</div>
                    </div>
                    <div className="space-y-1">
                      <div className="text-xs text-muted-foreground">Total Path Loss</div>
                      <div className="font-medium">{linkBudget.path_loss_db.toFixed(1)} dB</div>
                    </div>
                    <div className="space-y-1">
                      <div className="text-xs text-muted-foreground">Required SNR</div>
                      <div className="font-medium">{linkBudget.required_snr_db?.toFixed(1)} dB</div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Configure link parameters and compute budget to see results</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
