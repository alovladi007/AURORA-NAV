'use client';

import React, { useState } from 'react';
import dynamic from 'next/dynamic';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

type CodeType = 'repetition' | 'hamming' | 'reed-solomon' | 'convolutional';

export default function FECPage() {
  const [codeType, setCodeType] = useState<CodeType>('hamming');
  const [messageLength, setMessageLength] = useState(100);
  const [errorRate, setErrorRate] = useState(0.1);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const codeSpecs: Record<CodeType, any> = {
    repetition: { name: 'Repetition Code (3x)', rate: 1/3, corrects: 1 },
    hamming: { name: 'Hamming (7,4)', rate: 4/7, corrects: 1 },
    'reed-solomon': { name: 'Reed-Solomon (255,223)', rate: 223/255, corrects: 16 },
    convolutional: { name: 'Convolutional (1/2, K=7)', rate: 1/2, corrects: 'variable' },
  };

  const runSimulation = async () => {
    setIsLoading(true);
    try {
      const spec = codeSpecs[codeType];

      // Generate random message
      const messageBits = Array.from({ length: messageLength }, () => Math.random() > 0.5 ? 1 : 0);

      // Encode (simplified)
      const codeRate = typeof spec.rate === 'number' ? spec.rate : 0.5;
      const encodedLength = Math.ceil(messageLength / codeRate);
      const encodedBits = new Array(encodedLength).fill(0);
      for (let i = 0; i < messageLength; i++) {
        encodedBits[i] = messageBits[i];
      }

      // Add channel errors
      const receivedBits = encodedBits.map((bit) => {
        return Math.random() < errorRate ? 1 - bit : bit;
      });

      // Calculate errors
      const numErrors = receivedBits.reduce((sum, bit, i) => sum + (bit !== encodedBits[i] ? 1 : 0), 0);

      // Decode with error correction (simplified)
      const correctedBits = [...receivedBits];
      let numCorrected = 0;

      if (codeType === 'repetition') {
        // Simple majority voting
        for (let i = 0; i < messageLength; i++) {
          const votes = [receivedBits[i*3], receivedBits[i*3+1], receivedBits[i*3+2]];
          const sum = votes.reduce((a, b) => a + b, 0);
          correctedBits[i] = sum >= 2 ? 1 : 0;
          if (correctedBits[i] !== receivedBits[i]) numCorrected++;
        }
      } else {
        // Simulate correction for other codes
        const correctionProbability = Math.min(0.9, 1 - errorRate * 2);
        for (let i = 0; i < encodedLength; i++) {
          if (receivedBits[i] !== encodedBits[i] && Math.random() < correctionProbability) {
            correctedBits[i] = encodedBits[i];
            numCorrected++;
          }
        }
      }

      // Calculate final error rate
      const uncorrectedErrors = correctedBits.reduce((sum, bit, i) => sum + (bit !== encodedBits[i] ? 1 : 0), 0);
      const berBefore = numErrors / encodedLength;
      const berAfter = uncorrectedErrors / encodedLength;
      const codingGain = 10 * Math.log10(berBefore / Math.max(berAfter, 1e-6));

      setSimulationData({
        spec,
        message: messageBits,
        encoded: encodedBits,
        received: receivedBits,
        corrected: correctedBits,
        metrics: {
          messageLength,
          encodedLength,
          codeRate,
          numErrors,
          numCorrected,
          uncorrectedErrors,
          berBefore,
          berAfter,
          codingGain,
        },
      });
    } catch (error) {
      console.error('Error running simulation:', error);
      alert('Error running FEC simulation.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Forward Error Correction (FEC)</h1>
        <p className="text-muted-foreground">
          Demonstrate error correction coding schemes for reliable underwater acoustic communications.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set FEC parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Code Type</Label>
              <Select value={codeType} onValueChange={(value) => setCodeType(value as CodeType)}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="repetition">Repetition (3x)</SelectItem>
                  <SelectItem value="hamming">Hamming (7,4)</SelectItem>
                  <SelectItem value="reed-solomon">Reed-Solomon</SelectItem>
                  <SelectItem value="convolutional">Convolutional</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label>Message Length (bits): {messageLength}</Label>
              <Slider value={[messageLength]} onValueChange={(v) => setMessageLength(v[0])} min={10} max={500} step={10} />
            </div>

            <div className="space-y-2">
              <Label>Channel Error Rate: {(errorRate * 100).toFixed(1)}%</Label>
              <Slider value={[errorRate * 100]} onValueChange={(v) => setErrorRate(v[0] / 100)} min={0} max={30} step={1} />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run FEC Simulation'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">Results</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Code Rate:</span>
                    <span>{simulationData.metrics.codeRate.toFixed(3)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Errors Injected:</span>
                    <span className="text-red-600">{simulationData.metrics.numErrors}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Errors Corrected:</span>
                    <span className="text-green-600">{simulationData.metrics.numCorrected}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Coding Gain:</span>
                    <Badge variant="default">{simulationData.metrics.codingGain.toFixed(1)} dB</Badge>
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
                  <CardTitle>Bit Error Comparison</CardTitle>
                  <CardDescription>Before and after error correction</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: ['Before FEC', 'After FEC'],
                        y: [simulationData.metrics.berBefore * 100, simulationData.metrics.berAfter * 100],
                        type: 'bar',
                        marker: { color: ['#ef4444', '#10b981'] },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      yaxis: { title: 'Bit Error Rate (%)' },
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
                  <CardTitle>Code Performance Summary</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-4 gap-4">
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{simulationData.metrics.encodedLength}</div>
                      <div className="text-xs text-muted-foreground">Encoded Bits</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold text-red-600">{simulationData.metrics.numErrors}</div>
                      <div className="text-xs text-muted-foreground">Channel Errors</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold text-green-600">{simulationData.metrics.numCorrected}</div>
                      <div className="text-xs text-muted-foreground">Corrected</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{simulationData.metrics.codingGain.toFixed(1)}dB</div>
                      <div className="text-xs text-muted-foreground">Coding Gain</div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <p>Select code type and run simulation to see FEC performance</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
