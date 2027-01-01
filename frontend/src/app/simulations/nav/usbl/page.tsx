'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import Plot from '@/components/PlotlyChart';
import { apiPost, SIMULATION_API, handleAPIError } from '@/lib/api-config';
import { adaptUsbl } from '@/lib/nav-samples';

type Fixes = ReturnType<typeof adaptUsbl>;

function Comparison({ title, unit, reference, measured, wrap }: {
  title: string; unit: string; reference: number[]; measured: number[]; wrap?: boolean;
}) {
  const fix = reference.map((_, i) => i + 1);
  return <Card className="min-w-0">
    <CardHeader>
      <CardTitle>{title}</CardTitle>
      <CardDescription>
        {wrap ? 'Reference bearings wrap at ±180°. Points preserve the angle discontinuity.'
          : 'Reference values and simulated readings by fix.'}
      </CardDescription>
    </CardHeader>
    <CardContent>
      <Plot
        data={[
          {
            x: fix, y: reference, type: 'scatter', mode: wrap ? 'markers' : 'lines',
            name: 'Reference', line: { color: '#11735b', width: 2 },
            marker: { size: 5, color: '#11735b' },
          },
          {
            x: fix, y: measured, type: 'scatter', mode: 'markers',
            name: 'Measured', marker: { size: 4, color: '#2563ac', opacity: 0.75 },
          },
        ]}
        layout={{
          autosize: true,
          xaxis: { title: 'Fix number' }, yaxis: { title: title + ' (' + unit + ')' },
          legend: { orientation: 'h', y: 1.2 }, margin: { l: 70, r: 20, t: 38, b: 50 },
        }}
        useResizeHandler style={{ width: '100%', height: '285px' }}
      />
    </CardContent>
  </Card>;
}

function Results({ data }: { data: Fixes }) {
  const reference = data.true_position;
  const fixes = data.measured_position;
  const origin = data.transceiver;
  return <>
    <Card>
      <CardHeader>
        <CardTitle>Simulated fixes in 3D</CardTitle>
        <CardDescription>
          The reference circle has a 100 m radius and sits 50 m below the surface.
          Negative Z values indicate positions below the transceiver.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Plot
          data={[
            {
              x: [origin[0]], y: [origin[1]], z: [origin[2]], type: 'scatter3d',
              mode: 'markers', name: 'Transceiver',
              marker: { size: 8, color: '#b94815', symbol: 'diamond' },
            },
            {
              ...reference, type: 'scatter3d', mode: 'lines', name: 'Reference path',
              line: { color: '#11735b', width: 4 },
            },
            {
              ...fixes, type: 'scatter3d', mode: 'markers', name: 'Simulated fixes',
              marker: { size: 3, color: '#2563ac' },
            },
          ]}
          layout={{
            autosize: true, legend: { orientation: 'h' },
            scene: {
              xaxis: { title: 'X (m)' }, yaxis: { title: 'Y (m)' }, zaxis: { title: 'Z (m)' },
              aspectmode: 'data',
            },
            margin: { l: 0, r: 0, t: 15, b: 20 },
          }}
          useResizeHandler style={{ width: '100%', height: '400px' }}
        />
      </CardContent>
    </Card>
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <Card className="min-w-0">
        <CardHeader>
          <CardTitle>3D position error</CardTitle>
          <CardDescription>Distance between each fix and its reference point.</CardDescription>
        </CardHeader>
        <CardContent>
          <Plot
            data={[{
              x: data.errors.map((_, i) => i + 1), y: data.errors,
              type: 'scatter', mode: 'lines', name: 'Error', line: { color: '#b94815', width: 1.5 },
            }]}
            layout={{
              autosize: true, xaxis: { title: 'Fix number' },
              yaxis: { title: 'Error (m)', rangemode: 'tozero' },
              margin: { l: 62, r: 20, t: 20, b: 50 },
            }}
            useResizeHandler style={{ width: '100%', height: '285px' }}
          />
        </CardContent>
      </Card>
      <Comparison title="Slant range" unit="m" reference={data.ranges.true} measured={data.ranges.measured} />
      <Comparison title="Azimuth" unit="°" reference={data.angles.azimuthTrue}
        measured={data.angles.azimuthMeasured} wrap />
      <Comparison title="Elevation" unit="°" reference={data.angles.elevationTrue}
        measured={data.angles.elevationMeasured} />
    </div>
  </>;
}

export default function USBLPage() {
  const [count, setCount] = useState('100');
  const [rangeNoise, setRangeNoise] = useState(0.5);
  const [angleNoise, setAngleNoise] = useState(2);
  const [data, setData] = useState<Fixes | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fixes = Number(count);
  const valid = Number.isInteger(fixes) && fixes >= 10 && fixes <= 2000;

  async function run(event: React.FormEvent) {
    event.preventDefault();
    if (!valid || busy) return;
    setBusy(true);
    setData(null);
    setError(null);
    try {
      const result = await apiPost<unknown>(SIMULATION_API.USBL_POSITIONING, {
        num_fixes: fixes, range_noise: rangeNoise, bearing_noise_deg: angleNoise,
      });
      setData(adaptUsbl(result, fixes));
    } catch (cause) {
      setError(handleAPIError(cause));
    } finally {
      setBusy(false);
    }
  }

  return <div className="container mx-auto p-6 space-y-6">
    <div className="space-y-2">
      <h1 className="text-3xl font-bold">Ultra-Short Baseline (USBL) Positioning</h1>
      <p className="text-muted-foreground">
        Compare simulated acoustic fixes with a circular reference path. The demo uses
        seed 42 and applies the angle setting independently to azimuth and elevation.
      </p>
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
      <Card>
        <CardHeader>
          <CardTitle>Configuration</CardTitle>
          <CardDescription>Noise values are standard deviations for this simulation.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <form onSubmit={run} onChange={() => { setData(null); setError(null); }}>
            <fieldset className="space-y-5" disabled={busy}>
              <div className="space-y-2">
                <Label htmlFor="fixes">Number of fixes</Label>
                <Input id="fixes" type="number" min={10} max={2000} step={1} required
                  value={count} onChange={e => setCount(e.target.value)} aria-invalid={!valid} />
                {!valid && <p role="alert" className="text-sm text-red-700">Enter 10 to 2,000 whole fixes.</p>}
              </div>
              <div className="space-y-2">
                <Label htmlFor="range-noise">Range noise · {rangeNoise.toFixed(1)} m</Label>
                <input id="range-noise" className="w-full accent-accent" type="range"
                  min="0" max="5" step="0.1" value={rangeNoise}
                  onChange={e => setRangeNoise(e.target.valueAsNumber)} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="angle-noise">Angle noise · {angleNoise.toFixed(1)}°</Label>
                <input id="angle-noise" className="w-full accent-accent" type="range"
                  min="0" max="10" step="0.1" value={angleNoise}
                  onChange={e => setAngleNoise(e.target.valueAsNumber)} />
              </div>
              <Button type="submit" disabled={!valid || busy} className="w-full">
                {busy ? 'Running…' : 'Run USBL Simulation'}
              </Button>
            </fieldset>
          </form>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          {data && <div className="pt-4 border-t space-y-2" role="status">
            <h3 className="font-semibold">3D error across {data.num_fixes} fixes</h3>
            <dl className="space-y-2 text-sm tabular-nums">
              <div className="flex justify-between"><dt>Mean</dt><dd>{data.metrics.avg_error_m.toFixed(2)} m</dd></div>
              <div className="flex justify-between"><dt>Root mean square</dt><dd>{data.metrics.rms_error_m.toFixed(2)} m</dd></div>
              <div className="flex justify-between"><dt>Maximum</dt><dd>{data.metrics.max_error_m.toFixed(2)} m</dd></div>
              <div className="flex justify-between"><dt>Mean relative to range</dt><dd>{data.metrics.error_percent_of_range.toFixed(2)}%</dd></div>
            </dl>
          </div>}
        </CardContent>
      </Card>
      <div className="lg:col-span-2 min-w-0 space-y-4">
        {data ? <Results data={data} /> : <Card>
          <CardContent className="flex items-center justify-center h-64 text-muted-foreground" role="status">
            {busy ? 'Calculating fixes…' : 'Run the simulation to inspect positions, ranges and both angles.'}
          </CardContent>
        </Card>}
      </div>
    </div>
  </div>;
}
