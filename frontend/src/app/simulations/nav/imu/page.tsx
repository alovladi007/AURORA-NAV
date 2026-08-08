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

type IMUGrade = 'consumer' | 'tactical' | 'navigation' | 'strategic';

export default function IMUPage() {
  const [imuGrade, setImuGrade] = useState<IMUGrade>('tactical');
  const [duration, setDuration] = useState(3600);
  const [temperature, setTemperature] = useState(20);
  const [simulationData, setSimulationData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const imuSpecs: Record<IMUGrade, any> = {
    consumer: {
      name: 'Consumer Grade (MEMS)',
      gyroBiasStability: 10.0, // deg/hr
      gyroNoiseDensity: 0.05, // deg/sqrt(hr)
      accelBiasStability: 0.1, // mg
      accelNoiseDensity: 0.05, // mg/sqrt(Hz)
      cost: '$10-$100',
    },
    tactical: {
      name: 'Tactical Grade',
      gyroBiasStability: 1.0,
      gyroNoiseDensity: 0.01,
      accelBiasStability: 0.01,
      accelNoiseDensity: 0.01,
      cost: '$1k-$10k',
    },
    navigation: {
      name: 'Navigation Grade',
      gyroBiasStability: 0.01,
      gyroNoiseDensity: 0.001,
      accelBiasStability: 0.001,
      accelNoiseDensity: 0.001,
      cost: '$10k-$100k',
    },
    strategic: {
      name: 'Strategic Grade',
      gyroBiasStability: 0.001,
      gyroNoiseDensity: 0.0001,
      accelBiasStability: 0.0001,
      accelNoiseDensity: 0.0001,
      cost: '$100k+',
    },
  };

  const runSimulation = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const specs = imuSpecs[imuGrade];

      // Convert duration from seconds to hours for backend API
      const durationHours = duration / 3600;

      // Call the backend Allan variance analysis API with correct parameters
      const response = await apiPost(SIMULATION_API.ALLAN_VARIANCE, {
        duration_hours: Math.max(0.1, durationHours), // Minimum 0.1 hours (6 minutes)
        rate_hz: 100.0,
        imu_grade: imuGrade,
      });

      // Parse backend response
      const results = response.results;

      // Extract Allan variance data from gyro x-axis for the main plot
      const gyroXData = results.gyro?.x || {};
      const allanTimes = gyroXData.tau || [];
      const allanDev = gyroXData.adev || [];

      // Generate time series for visualization (synthetic based on specs)
      const numSamples = Math.min(1000, Math.floor(duration));
      const timeArray = Array.from({ length: numSamples }, (_, i) => i * (duration / numSamples));

      // Generate gyro bias drift simulation based on IMU grade
      const biasScale = specs.gyroBiasStability / 3600; // Convert deg/hr to deg/s
      const generateBiasDrift = (seed: number) => {
        let bias = 0;
        const data: number[] = [];
        for (let i = 0; i < numSamples; i++) {
          bias += (Math.random() - 0.5) * biasScale * 0.1;
          data.push(bias);
        }
        return data;
      };

      // Generate accelerometer bias (steady with small noise)
      const accelBiasScale = specs.accelBiasStability * 9.81 / 1000; // Convert mg to m/s^2
      const generateAccelBias = (axis: 'x' | 'y' | 'z') => {
        return timeArray.map(() => {
          const baseValue = axis === 'z' ? 9.81 : 0; // Z includes gravity
          return baseValue + (Math.random() - 0.5) * accelBiasScale * 2;
        });
      };

      // Calculate position error growth (integrating drift)
      const positionError = timeArray.map((t, i) => {
        // Position error grows quadratically with time due to gyro bias
        const timeHours = t / 3600;
        return specs.gyroBiasStability * Math.pow(timeHours, 2) * 1852 * 0.1; // Approx nm to meters
      });

      setSimulationData({
        specs,
        time: timeArray,
        gyro: {
          biasX: generateBiasDrift(1),
          biasY: generateBiasDrift(2),
          biasZ: generateBiasDrift(3),
          noiseX: [],
          noiseY: [],
          noiseZ: [],
        },
        accel: {
          biasX: generateAccelBias('x'),
          biasY: generateAccelBias('y'),
          biasZ: generateAccelBias('z'),
        },
        allan: {
          times: allanTimes,
          variance: allanDev,
        },
        errors: {
          heading: timeArray.map((_, i) => (i / numSamples) * specs.gyroBiasStability * (duration / 3600)),
          position: positionError,
        },
      });
    } catch (err) {
      console.error('Error running simulation:', err);
      setError(err instanceof Error ? err.message : 'Failed to run IMU characterization');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">IMU Characterization and Error Analysis</h1>
        <p className="text-muted-foreground">
          Analyze gyroscope and accelerometer error characteristics for different IMU grades and operating conditions.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <CardDescription>Set IMU parameters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>IMU Grade</Label>
              <Select value={imuGrade} onValueChange={(value) => setImuGrade(value as IMUGrade)}>
                <SelectTrigger>
                  <SelectValue placeholder="Select IMU grade" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="consumer">Consumer (MEMS)</SelectItem>
                  <SelectItem value="tactical">Tactical</SelectItem>
                  <SelectItem value="navigation">Navigation</SelectItem>
                  <SelectItem value="strategic">Strategic</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label>Duration (seconds): {duration}</Label>
              <Slider
                value={[duration]}
                onValueChange={(value) => setDuration(value[0])}
                min={600}
                max={7200}
                step={600}
              />
            </div>

            <div className="space-y-2">
              <Label>Temperature (°C): {temperature}</Label>
              <Slider
                value={[temperature]}
                onValueChange={(value) => setTemperature(value[0])}
                min={-10}
                max={50}
                step={5}
              />
            </div>

            <Button onClick={runSimulation} disabled={isLoading} className="w-full">
              {isLoading ? 'Running...' : 'Run Characterization'}
            </Button>

            {simulationData && (
              <div className="pt-4 border-t space-y-2">
                <h3 className="font-semibold">IMU Specifications</h3>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Grade:</span>
                    <Badge variant="default">{simulationData.specs.name}</Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Gyro Bias:</span>
                    <span>{simulationData.specs.gyroBiasStability} deg/hr</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Accel Bias:</span>
                    <span>{simulationData.specs.accelBiasStability} mg</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Typical Cost:</span>
                    <span>{simulationData.specs.cost}</span>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Visualization Panel */}
        <div className="lg:col-span-2 space-y-4">
          {error ? (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-red-500">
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
                  <CardTitle>Gyroscope Bias Instability</CardTitle>
                  <CardDescription>Random walk of gyro bias over time</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time,
                        y: simulationData.gyro.biasX,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'X-axis',
                        line: { color: '#ef4444', width: 1.5 },
                      },
                      {
                        x: simulationData.time,
                        y: simulationData.gyro.biasY,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Y-axis',
                        line: { color: '#3b82f6', width: 1.5 },
                      },
                      {
                        x: simulationData.time,
                        y: simulationData.gyro.biasZ,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Z-axis',
                        line: { color: '#10b981', width: 1.5 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Bias (deg/s)' },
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
                  <CardTitle>Accelerometer Bias</CardTitle>
                  <CardDescription>Accelerometer bias for XYZ axes (Z includes gravity)</CardDescription>
                </CardHeader>
                <CardContent>
                  <Plot
                    data={[
                      {
                        x: simulationData.time,
                        y: simulationData.accel.biasX,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'X-axis',
                        line: { color: '#ef4444', width: 1 },
                      },
                      {
                        x: simulationData.time,
                        y: simulationData.accel.biasY,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Y-axis',
                        line: { color: '#3b82f6', width: 1 },
                      },
                      {
                        x: simulationData.time,
                        y: simulationData.accel.biasZ,
                        type: 'scatter',
                        mode: 'lines',
                        name: 'Z-axis',
                        line: { color: '#10b981', width: 1 },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      xaxis: { title: 'Time (s)' },
                      yaxis: { title: 'Acceleration (m/s²)' },
                      showlegend: true,
                      margin: { l: 60, r: 30, t: 30, b: 50 },
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '300px' }}
                  />
                </CardContent>
              </Card>

              <div className="grid grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle>Allan Deviation</CardTitle>
                    <CardDescription>Noise characterization</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.allan.times,
                          y: simulationData.allan.variance,
                          type: 'scatter',
                          mode: 'lines+markers',
                          name: 'Allan Deviation',
                          line: { color: '#8b5cf6', width: 2 },
                          marker: { size: 8 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Averaging Time (s)', type: 'log' },
                        yaxis: { title: 'Allan Deviation (deg/s)', type: 'log' },
                        showlegend: false,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '250px' }}
                    />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Position Error Growth</CardTitle>
                    <CardDescription>Error due to gyro bias</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Plot
                      data={[
                        {
                          x: simulationData.time,
                          y: simulationData.errors.position,
                          type: 'scatter',
                          mode: 'lines',
                          name: 'Position Error',
                          line: { color: '#ef4444', width: 2 },
                          fill: 'tozeroy',
                        },
                      ]}
                      layout={{
                        autosize: true,
                        xaxis: { title: 'Time (s)' },
                        yaxis: { title: 'Position Error (m)' },
                        showlegend: false,
                        margin: { l: 60, r: 20, t: 30, b: 50 },
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '250px' }}
                    />
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>IMU Grade Comparison</CardTitle>
                  <CardDescription>Performance characteristics across different grades</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b">
                          <th className="text-left p-2">Grade</th>
                          <th className="text-right p-2">Gyro Bias (deg/hr)</th>
                          <th className="text-right p-2">Accel Bias (mg)</th>
                          <th className="text-right p-2">Cost Range</th>
                          <th className="text-right p-2">Applications</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr className="border-b">
                          <td className="p-2">Consumer</td>
                          <td className="text-right p-2">10.0</td>
                          <td className="text-right p-2">0.1</td>
                          <td className="text-right p-2">$10-$100</td>
                          <td className="text-right p-2">Drones, phones</td>
                        </tr>
                        <tr className="border-b">
                          <td className="p-2">Tactical</td>
                          <td className="text-right p-2">1.0</td>
                          <td className="text-right p-2">0.01</td>
                          <td className="text-right p-2">$1k-$10k</td>
                          <td className="text-right p-2">ROVs, UAVs</td>
                        </tr>
                        <tr className="border-b">
                          <td className="p-2">Navigation</td>
                          <td className="text-right p-2">0.01</td>
                          <td className="text-right p-2">0.001</td>
                          <td className="text-right p-2">$10k-$100k</td>
                          <td className="text-right p-2">AUVs, submarines</td>
                        </tr>
                        <tr>
                          <td className="p-2">Strategic</td>
                          <td className="text-right p-2">0.001</td>
                          <td className="text-right p-2">0.0001</td>
                          <td className="text-right p-2">$100k+</td>
                          <td className="text-right p-2">ICBMs, spacecraft</td>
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
                  <p>Select IMU grade and run characterization to see error analysis</p>
                  <p className="text-sm mt-2">
                    Understand how sensor quality affects navigation accuracy and cost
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
