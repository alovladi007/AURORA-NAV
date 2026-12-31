'use client';

import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import Plot from '@/components/PlotlyChart';
import { SIMULATION_API, apiPost, handleAPIError } from '@/lib/api-config';
import { adaptImu, axes } from '@/lib/nav-samples';

type Run = ReturnType<typeof adaptImu>;
type Sensor = 'gyro' | 'accel';
const sensors: Sensor[] = ['gyro', 'accel'];
const names = { gyro: 'Gyroscope', accel: 'Accelerometer' };
const units = { gyro: 'rad/s', accel: 'm/s²' };
const colors = { x: '#b94815', y: '#136887', z: '#167365' };

function SensorPlot({ run, sensor, deviation, residual }: {
  run: Run; sensor: Sensor; deviation?: boolean; residual?: boolean;
}) {
  const analysis = run.characterization?.[sensor];
  if (deviation && !analysis) return null;
  const subtract = sensor === 'accel' && residual;
  const traces = axes.map(axis => {
    const curve = deviation ? analysis?.[axis] : null;
    const readings = run[sensor][axis];
    const y = curve ? curve.adev : subtract && axis === 'z'
      ? readings.map(value => value + 9.81)
      : readings;
    return {
      x: curve ? curve.tau : run.time_s,
      y, type: 'scatter', mode: curve ? 'lines+markers' : 'lines',
      name: axis.toUpperCase(), line: { color: colors[axis], width: curve ? 2 : 1 },
      marker: { size: 4 },
    };
  });
  const logarithmic = deviation && traces.every(trace => trace.y.every(value => value > 0));
  const quantity = deviation ? 'Allan deviation' : sensor === 'gyro' ? 'Angular rate'
    : subtract ? 'Residual' : 'Specific force';

  return <Card className="min-w-0">
    <CardHeader>
      <CardTitle>{names[sensor]} {deviation ? 'Allan deviation' : subtract ? 'residuals' : 'readings'}</CardTitle>
      <CardDescription>
        {deviation
          ? logarithmic ? 'Deviation by averaging time on logarithmic axes.'
            : 'Linear deviation axis to show zero values.'
          : subtract ? 'The static reference [0, 0, −9.81] m/s² has been subtracted.'
            : sensor === 'gyro' ? 'The reference angular rate is zero on all axes.'
              : 'The static Z component includes −9.81 m/s².'}
      </CardDescription>
    </CardHeader>
    <CardContent>
      <Plot
        data={traces}
        layout={{
          autosize: true, legend: { orientation: 'h', y: 1.18 },
          xaxis: { title: deviation ? 'Averaging time (s)' : 'Time (s)', type: deviation ? 'log' : 'linear' },
          yaxis: { title: quantity + ' (' + units[sensor] + ')', type: logarithmic ? 'log' : 'linear', automargin: true },
          margin: { l: 72, r: 20, t: 35, b: 50 },
        }}
        useResizeHandler style={{ width: '100%', height: '300px' }}
      />
    </CardContent>
  </Card>;
}

function Results({ run }: { run: Run }) {
  const [residual, setResidual] = useState(true);
  const { statistics } = run;
  return <>
    <Card>
      <CardHeader>
        <CardTitle>Standard deviation by axis</CardTitle>
        <CardDescription>
          Configured values describe white noise. The simulated records also include a random walk in bias.
          Each axis has {statistics.num_samples.toLocaleString('en-US')} samples at {run.sample_rate_hz} Hz.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-right tabular-nums whitespace-nowrap">
            <thead>
              <tr className="border-b">
                <th className="p-2 text-left">Sensor</th>
                <th className="p-2">Configured</th>
                {axes.map(axis => <th key={axis} className="p-2">{axis.toUpperCase()}</th>)}
              </tr>
            </thead>
            <tbody>
              {sensors.map(sensor => <tr key={sensor} className="border-b">
                <th scope="row" className="p-2 text-left font-medium">{names[sensor]} ({units[sensor]})</th>
                <td className="p-2">{statistics[`${sensor}_noise_std_configured`].toPrecision(4)}</td>
                {statistics[`${sensor}_noise_std_measured`].map((value, i) =>
                  <td className="p-2" key={axes[i]}>{value.toPrecision(4)}</td>)}
              </tr>)}
            </tbody>
          </table>
        </div>
        <p className="text-sm text-muted-foreground mt-4">
          The time plots show {run.time_s.length.toLocaleString('en-US')} returned points per axis.
          Statistics and Allan analysis use the full simulated record.
        </p>
        <label className="mt-4 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={residual} onChange={e => setResidual(e.target.checked)} />
          Subtract the static accelerometer reference
        </label>
      </CardContent>
    </Card>
    {sensors.map(sensor => <SensorPlot key={sensor} run={run} sensor={sensor} residual={residual} />)}
    {run.characterization ? <>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {sensors.map(sensor => <SensorPlot key={sensor} run={run} sensor={sensor} deviation />)}
      </div>
      <p className="text-sm text-muted-foreground">
        Allan deviation compares consecutive non-overlapping time averages. The curves cover
        the averaging times returned by the simulation. They cannot establish long-term
        stability or the performance of a physical device.
      </p>
    </> : <p className="rounded-md border p-4 text-sm" role="status">
      Allan deviation is unavailable for this run. The readings and standard deviations are still available.
    </p>}
  </>;
}

export default function IMUPage() {
  const [duration, setDuration] = useState('60');
  const [rate, setRate] = useState('100');
  const [gyro, setGyro] = useState(0.001);
  const [accel, setAccel] = useState(0.01);
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const seconds = Number(duration);
  const hz = Number(rate);
  const validTime = Number.isInteger(seconds) && seconds >= 10 && seconds <= 7200;
  const validRate = Number.isInteger(hz) && hz >= 1 && hz <= 1000;
  const samples = seconds * hz;
  const valid = validTime && validRate && samples <= 200_000;

  async function characterize(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !valid) return;
    setRun(null);
    setError(null);
    setBusy(true);
    try {
      const request = { duration: seconds, sample_rate: hz, gyro_noise: gyro, accel_noise: accel };
      const response = await apiPost<unknown>(SIMULATION_API.IMU_CHARACTERIZATION, request);
      setRun(adaptImu(response, request));
    } catch (cause) {
      setError(handleAPIError(cause));
    } finally {
      setBusy(false);
    }
  }

  return <div className="container mx-auto p-6 space-y-6">
    <div className="space-y-2">
      <h1 className="text-3xl font-bold">IMU Characterization</h1>
      <p className="text-muted-foreground">
        Explore a stationary six-axis inertial measurement unit. The server simulates
        angular rate and specific force with seed 42 for repeatable comparisons.
      </p>
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
      <Card>
        <CardHeader>
          <CardTitle>Bench test</CardTitle>
          <CardDescription>Set the sample window and per-sample white noise standard deviations.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <form onSubmit={characterize} onChange={() => { setRun(null); setError(null); }}>
            <fieldset disabled={busy} className="space-y-5">
              <div className="space-y-2">
                <Label htmlFor="duration">Duration (s)</Label>
                <Input id="duration" type="number" min={10} max={7200} step={1} required
                  value={duration} onChange={e => setDuration(e.target.value)} aria-invalid={!validTime} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="rate">Sample rate (Hz)</Label>
                <Input id="rate" type="number" min={1} max={1000} step={1} required
                  value={rate} onChange={e => setRate(e.target.value)} aria-invalid={!validRate} />
              </div>
              {valid ? <p className="text-sm text-muted-foreground">
                {samples.toLocaleString('en-US')} samples per axis
              </p> : <p role="alert" className="text-sm text-red-700">
                {!validTime ? 'Enter a whole duration from 10 to 7,200 seconds.'
                  : !validRate ? 'Enter a whole sample rate from 1 to 1,000 Hz.'
                    : 'Reduce duration or sample rate to stay within 200,000 samples per axis.'}
              </p>}
              <div className="space-y-2">
                <Label htmlFor="gyro">Gyroscope noise · {gyro.toFixed(4)} rad/s</Label>
                <input id="gyro" type="range" className="w-full accent-accent" min="0" max="0.01" step="0.0001"
                  value={gyro} onChange={e => setGyro(e.target.valueAsNumber)} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="accel">Accelerometer noise · {accel.toFixed(3)} m/s²</Label>
                <input id="accel" type="range" className="w-full accent-accent" min="0" max="0.1" step="0.001"
                  value={accel} onChange={e => setAccel(e.target.valueAsNumber)} />
              </div>
              <Button type="submit" className="w-full" disabled={busy || !valid}>
                {busy ? 'Analyzing…' : 'Run Characterization'}
              </Button>
            </fieldset>
          </form>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        </CardContent>
      </Card>
      <div className="lg:col-span-2 min-w-0 space-y-4">
        {run ? <Results run={run} /> : <Card>
          <CardContent role="status" className="flex items-center justify-center h-64 text-muted-foreground">
            {busy ? 'Analyzing six simulated channels…' : 'Run the bench test to compare readings and Allan deviation.'}
          </CardContent>
        </Card>}
      </div>
    </div>
  </div>;
}
