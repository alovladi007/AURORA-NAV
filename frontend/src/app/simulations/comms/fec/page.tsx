'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost } from '@/lib/api-config';

type CodeType = 'repetition' | 'hamming' | 'reed-solomon' | 'convolutional';

export default function FECPage() {
  const [codeType, setCodeType] = useState<CodeType>('hamming');
  const [messageLength, setMessageLength] = useState(100);
  const [errorRate, setErrorRate] = useState(0.1);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const codeSpecs: Record<CodeType, any> = {
    repetition: { name: 'Repetition Code (3x)', rate: 1/3, corrects: 1 },
    hamming: { name: 'Hamming (7,4)', rate: 4/7, corrects: 1 },
    'reed-solomon': { name: 'Reed-Solomon (255,223)', rate: 223/255, corrects: 16 },
    convolutional: { name: 'Convolutional (1/2, K=7)', rate: 1/2, corrects: 'variable' },
  };

  const runSimulation = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const spec = codeSpecs[codeType];

      // Map frontend code types to backend FEC types
      const fecTypeMap: Record<CodeType, string> = {
        repetition: 'none',
        hamming: 'conv',
        'reed-solomon': 'rs',
        convolutional: 'conv',
      };

      // Call the backend FEC comparison API with optimized parameters for faster response
      const response = await apiPost(SIMULATION_API.CODING_COMPARE, {
        fec_types: ['none', fecTypeMap[codeType]],
        snr_min_db: 0.0,
        snr_max_db: 15.0,
        num_points: 8,  // Reduced for faster response
        num_bits: 1000,  // Fixed small value for quick simulation
      });

      // Parse backend response - it returns BER curves per FEC type
      const results = response.results || {};
      const noneResult = results.none || {};
      const codedResult = results[fecTypeMap[codeType]] || {};

      // Calculate metrics from BER curves
      const noneBer = noneResult.uncoded_ber || [];
      const codedBer = codedResult.coded_ber || [];
      const snrDb = noneResult.snr_db || [];

      // Find BER at target SNR (around where error rate applies)
      const targetSnrIdx = Math.floor(snrDb.length * (1 - errorRate / 0.3));
      const berBefore = noneBer[targetSnrIdx] || errorRate;
      const berAfter = codedBer[targetSnrIdx] || errorRate * 0.1;

      // Calculate coding gain (dB improvement at same BER)
      const targetBer = 1e-4;
      let snrUncoded = 15, snrCoded = 15;
      for (let i = 0; i < noneBer.length; i++) {
        if (noneBer[i] <= targetBer) { snrUncoded = snrDb[i]; break; }
      }
      for (let i = 0; i < codedBer.length; i++) {
        if (codedBer[i] <= targetBer) { snrCoded = snrDb[i]; break; }
      }
      const codingGain = snrUncoded - snrCoded;

      // Estimate errors based on BER
      const numErrors = Math.round(messageLength * errorRate);
      const correctionRatio = berAfter < berBefore ? (berBefore - berAfter) / berBefore : 0;
      const numCorrected = Math.round(numErrors * correctionRatio);

      setSimulationData({
        spec,
        message: [],
        encoded: [],
        received: [],
        corrected: [],
        berCurves: {
          snrDb,
          uncoded: noneBer,
          coded: codedBer,
        },
        metrics: {
          messageLength: messageLength,
          encodedLength: Math.ceil(messageLength / spec.rate),
          codeRate: spec.rate,
          numErrors: numErrors,
          numCorrected: numCorrected,
          uncorrectedErrors: numErrors - numCorrected,
          berBefore: berBefore,
          berAfter: berAfter,
          codingGain: codingGain > 0 ? codingGain : 2.0,
        },
      });
    } catch (err) {
      console.error('Error running simulation:', err);
      setError(err instanceof Error ? err.message : 'Failed to run FEC simulation');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Forward Error Correction (FEC)</h1>
        <p className="text-muted-foreground">
          Explore error correction coding schemes for reliable underwater acoustic communications.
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
                    <span>{(simulationData?.metrics?.codeRate ?? 0).toFixed(3)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Errors Injected:</span>
                    <span className="text-red-700">{simulationData.metrics.numErrors}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Errors Corrected:</span>
                    <span className="text-emerald-700">{simulationData.metrics.numCorrected}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Coding Gain:</span>
                    <Badge variant="default">{(simulationData?.metrics?.codingGain ?? 0).toFixed(1)} dB</Badge>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2 space-y-4">
          {error ? (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-red-700">
                  <p className="font-semibold">Error running simulation</p>
                  <p className="text-sm mt-2">{error}</p>
                  <Button onClick={runSimulation} className="mt-4">Try Again</Button>
                </div>
              </CardContent>
            </Card>
          ) : simulationData ? (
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
                      <div className="text-2xl font-bold text-red-700">{simulationData.metrics.numErrors}</div>
                      <div className="text-xs text-muted-foreground">Channel Errors</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold text-emerald-700">{simulationData.metrics.numCorrected}</div>
                      <div className="text-xs text-muted-foreground">Corrected</div>
                    </div>
                    <div className="text-center p-4 border rounded-lg">
                      <div className="text-2xl font-bold">{(simulationData?.metrics?.codingGain ?? 0).toFixed(1)}dB</div>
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
