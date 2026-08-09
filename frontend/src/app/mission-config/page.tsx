'use client';

import React, { useState, useEffect } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { AlertCircle, CheckCircle2, Settings, Compass, Radio, Target, Rocket } from 'lucide-react';
import { SIMULATION_API, apiGet, apiPost } from '@/lib/api-config';

interface NavigationPreset {
  grade: string;
  imu: any;
  dvl: any;
  lbl: any;
  expected_drift_percent: number;
  expected_cep_m: number;
}

interface CommunicationsPreset {
  mode: string;
  acoustic_modem: any;
  relay_buoys: any;
  fec_enabled: boolean;
}

interface MissionPreset {
  mission_type: string;
  navigation: NavigationPreset;
  communications: CommunicationsPreset;
  depth_range_m: [number, number];
  total_path_km: number;
  duration_hr: number;
}

export default function MissionConfigPage() {
  const [navigationPreset, setNavigationPreset] = useState('tactical');
  const [communicationsPreset, setCommunicationsPreset] = useState('standard');
  const [missionPreset, setMissionPreset] = useState('survey');
  const [systemConfig, setSystemConfig] = useState<any>(null);
  const [presetsSummary, setPresetsSummary] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    loadPresetsSummary();
  }, []);

  const loadPresetsSummary = async () => {
    try {
      const data = await apiGet('/api/v1/presets/summary');
      setPresetsSummary(data);
    } catch (error) {
      console.error('Error loading presets summary:', error);
    }
  };

  const configureSystem = async () => {
    setIsLoading(true);
    try {
      const data = await apiPost('/api/v1/presets/configure', {
        navigation_preset: navigationPreset,
        communications_preset: communicationsPreset,
        mission_preset: missionPreset
      });
      setSystemConfig(data);
    } catch (error) {
      console.error('Error configuring system:', error);
      alert('Error configuring system. Make sure the backend is running.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold flex items-center gap-2">
          <Settings className="h-8 w-8" />
          Mission Configurator
        </h1>
        <p className="text-muted-foreground">
          Configure your AUV system with analysis-validated presets for optimal performance
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Configuration Panel */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>System Configuration</CardTitle>
            <CardDescription>Select presets based on mission requirements</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {/* Navigation Preset */}
            <div className="space-y-2">
              <Label className="flex items-center gap-2">
                <Compass className="h-4 w-4" />
                Navigation System
              </Label>
              <Select value={navigationPreset} onValueChange={setNavigationPreset}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="basic">Basic (Consumer IMU + DVL)</SelectItem>
                  <SelectItem value="tactical">Tactical (Recommended)</SelectItem>
                  <SelectItem value="precision">Precision (+ LBL)</SelectItem>
                  <SelectItem value="survey">Survey Grade</SelectItem>
                </SelectContent>
              </Select>
              {navigationPreset === 'tactical' && (
                <Badge className="bg-green-500">Recommended</Badge>
              )}
            </div>

            {/* Communications Preset */}
            <div className="space-y-2">
              <Label className="flex items-center gap-2">
                <Radio className="h-4 w-4" />
                Communications System
              </Label>
              <Select value={communicationsPreset} onValueChange={setCommunicationsPreset}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="short_range">Short Range (500m, 25kHz)</SelectItem>
                  <SelectItem value="standard">Standard (1km, 15kHz)</SelectItem>
                  <SelectItem value="long_range">Long Range (1.5km, 10kHz)</SelectItem>
                  <SelectItem value="satellite">Satellite Uplink</SelectItem>
                </SelectContent>
              </Select>
              {communicationsPreset === 'standard' && (
                <Badge className="bg-green-500">Recommended</Badge>
              )}
            </div>

            {/* Mission Preset */}
            <div className="space-y-2">
              <Label className="flex items-center gap-2">
                <Target className="h-4 w-4" />
                Mission Type
              </Label>
              <Select value={missionPreset} onValueChange={setMissionPreset}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="survey">Deep Water Survey</SelectItem>
                  <SelectItem value="inspection">Harbor Inspection</SelectItem>
                  <SelectItem value="transit">Long-Range Transit</SelectItem>
                  <SelectItem value="search">Search Pattern</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <Button onClick={configureSystem} disabled={isLoading} className="w-full">
              <Rocket className="mr-2 h-4 w-4" />
              {isLoading ? 'Configuring...' : 'Configure System'}
            </Button>
          </CardContent>
        </Card>

        {/* Results Panel */}
        <div className="lg:col-span-2 space-y-4">
          {systemConfig ? (
            <Tabs defaultValue="navigation" className="w-full">
              <TabsList className="grid w-full grid-cols-4">
                <TabsTrigger value="navigation">Navigation</TabsTrigger>
                <TabsTrigger value="communications">Communications</TabsTrigger>
                <TabsTrigger value="mission">Mission</TabsTrigger>
                <TabsTrigger value="derived">Analysis</TabsTrigger>
              </TabsList>

              <TabsContent value="navigation">
                <Card>
                  <CardHeader>
                    <CardTitle>Navigation Configuration</CardTitle>
                    <CardDescription>Sensor fusion and positioning system</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">IMU Grade</div>
                        <div className="font-medium">{systemConfig.navigation?.imu?.grade || 'N/A'}</div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">DVL Altitude</div>
                        <div className="font-medium">{systemConfig.navigation?.dvl?.max_altitude_m || 'N/A'} m</div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">LBL Array</div>
                        <div className="font-medium">
                          {systemConfig.navigation?.lbl ?
                            `${systemConfig.navigation.lbl.num_transponders} transponders` :
                            'Not configured'}
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Expected Drift</div>
                        <div className="font-medium text-emerald-700">
                          {systemConfig.navigation?.expected_drift_percent || 'N/A'}%
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Expected CEP</div>
                        <div className="font-medium">
                          {systemConfig.navigation?.expected_cep_m || 'N/A'} m
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Pressure Sensor</div>
                        <div className="font-medium">
                          {systemConfig.navigation?.pressure_sensor ? 'Enabled' : 'Disabled'}
                        </div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="communications">
                <Card>
                  <CardHeader>
                    <CardTitle>Communications Configuration</CardTitle>
                    <CardDescription>Acoustic modem and relay network</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Mode</div>
                        <div className="font-medium">{systemConfig.communications?.mode || 'N/A'}</div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Frequency</div>
                        <div className="font-medium">
                          {systemConfig.communications?.acoustic_modem?.frequency_khz || 'N/A'} kHz
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Data Rate</div>
                        <div className="font-medium">
                          {systemConfig.communications?.acoustic_modem?.data_rate_bps || 'N/A'} bps
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Max Range</div>
                        <div className="font-medium">
                          {systemConfig.communications?.acoustic_modem?.max_range_m || 'N/A'} m
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">Relay Buoys</div>
                        <div className="font-medium">
                          {systemConfig.communications?.relay_buoys?.num_buoys || 0} units
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="text-sm text-muted-foreground">FEC Coding</div>
                        <div className="font-medium">
                          {systemConfig.communications?.fec_enabled ? 'Enabled (Convolutional)' : 'Disabled'}
                        </div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="mission">
                <Card>
                  <CardHeader>
                    <CardTitle>Mission Parameters</CardTitle>
                    <CardDescription>Operating envelope and constraints</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {systemConfig.mission ? (
                      <div className="grid grid-cols-2 gap-4">
                        <div className="space-y-1">
                          <div className="text-sm text-muted-foreground">Mission Type</div>
                          <div className="font-medium">{systemConfig.mission.mission_type}</div>
                        </div>
                        <div className="space-y-1">
                          <div className="text-sm text-muted-foreground">Depth Range</div>
                          <div className="font-medium">
                            {systemConfig.mission.depth_range_m?.[0]} - {systemConfig.mission.depth_range_m?.[1]} m
                          </div>
                        </div>
                        <div className="space-y-1">
                          <div className="text-sm text-muted-foreground">Total Path</div>
                          <div className="font-medium">{systemConfig.mission.total_path_km} km</div>
                        </div>
                        <div className="space-y-1">
                          <div className="text-sm text-muted-foreground">Duration</div>
                          <div className="font-medium">{systemConfig.mission.duration_hr} hours</div>
                        </div>
                        <div className="space-y-1">
                          <div className="text-sm text-muted-foreground">Speed</div>
                          <div className="font-medium">{systemConfig.mission.speed_ms} m/s</div>
                        </div>
                        <div className="space-y-1">
                          <div className="text-sm text-muted-foreground">Battery Reserve</div>
                          <div className="font-medium">{systemConfig.mission.battery_reserve_percent}%</div>
                        </div>
                      </div>
                    ) : (
                      <p className="text-muted-foreground">No mission preset selected</p>
                    )}
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="derived">
                <Card>
                  <CardHeader>
                    <CardTitle>Performance Analysis</CardTitle>
                    <CardDescription>Derived parameters and feasibility check</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {systemConfig.derived && (
                      <div className="space-y-6">
                        {/* Navigation Performance */}
                        <div>
                          <h4 className="font-semibold mb-2">Navigation Performance</h4>
                          <div className="grid grid-cols-2 gap-4">
                            <div className="flex items-center gap-2">
                              {systemConfig.derived.navigation_performance?.meets_2_percent_target ? (
                                <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                              ) : (
                                <AlertCircle className="h-5 w-5 text-red-700" />
                              )}
                              <span>Drift &lt; 2%: {systemConfig.derived.navigation_performance?.expected_drift_percent}%</span>
                            </div>
                            <div className="flex items-center gap-2">
                              {systemConfig.derived.navigation_performance?.meets_20m_cep_target ? (
                                <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                              ) : (
                                <AlertCircle className="h-5 w-5 text-amber-700" />
                              )}
                              <span>CEP &lt; 20m: {systemConfig.derived.navigation_performance?.expected_cep_m}m</span>
                            </div>
                          </div>
                        </div>

                        {/* Communications Performance */}
                        <div>
                          <h4 className="font-semibold mb-2">Communications Performance</h4>
                          <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-1">
                              <div className="text-sm text-muted-foreground">Coverage Area</div>
                              <div className="font-medium">
                                {systemConfig.derived.communications_performance?.coverage_area_km2?.toFixed(2)} km²
                              </div>
                            </div>
                            <div className="space-y-1">
                              <div className="text-sm text-muted-foreground">Est. Latency</div>
                              <div className="font-medium">
                                {systemConfig.derived.communications_performance?.estimated_latency_ms?.toFixed(0)} ms
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* Mission Feasibility */}
                        {systemConfig.derived.mission_feasibility && (
                          <div>
                            <h4 className="font-semibold mb-2">Mission Feasibility</h4>
                            <div className="flex items-center gap-2 mb-2">
                              {systemConfig.derived.mission_feasibility.feasible ? (
                                <Badge className="bg-green-500">
                                  <CheckCircle2 className="mr-1 h-3 w-3" />
                                  Mission Feasible
                                </Badge>
                              ) : (
                                <Badge variant="destructive">
                                  <AlertCircle className="mr-1 h-3 w-3" />
                                  Time Exceeded
                                </Badge>
                              )}
                            </div>
                            <div className="grid grid-cols-2 gap-4">
                              <div className="space-y-1">
                                <div className="text-sm text-muted-foreground">Est. Mission Time</div>
                                <div className="font-medium">
                                  {systemConfig.derived.mission_feasibility.estimated_mission_time_hr?.toFixed(2)} hr
                                </div>
                              </div>
                              <div className="space-y-1">
                                <div className="text-sm text-muted-foreground">Time Margin</div>
                                <div className={`font-medium ${systemConfig.derived.mission_feasibility.time_margin_hr > 0 ? 'text-emerald-700' : 'text-red-700'}`}>
                                  {systemConfig.derived.mission_feasibility.time_margin_hr?.toFixed(2)} hr
                                </div>
                              </div>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </CardContent>
                </Card>
              </TabsContent>
            </Tabs>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center h-96">
                <div className="text-center text-muted-foreground">
                  <Settings className="h-12 w-12 mx-auto mb-4 opacity-50" />
                  <p>Select your system presets and click &quot;Configure System&quot; to see the configuration</p>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Recommendations Card */}
          {presetsSummary && (
            <Card>
              <CardHeader>
                <CardTitle>Analysis-Based Recommendations</CardTitle>
                <CardDescription>Based on comprehensive system analysis for 50-100m, 3-8km, 1.5-3hr missions</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
                  <div>
                    <h4 className="font-semibold mb-2">Navigation</h4>
                    <ul className="space-y-1 text-muted-foreground">
                      <li>• Tactical IMU (HG1700-class)</li>
                      <li>• 4-beam DVL, 200m altitude</li>
                      <li>• Optional: 4-transponder LBL</li>
                    </ul>
                  </div>
                  <div>
                    <h4 className="font-semibold mb-2">Communications</h4>
                    <ul className="space-y-1 text-muted-foreground">
                      <li>• 15kHz acoustic modem</li>
                      <li>• 3-4 relay buoys</li>
                      <li>• Convolutional FEC (R=1/2)</li>
                    </ul>
                  </div>
                  <div>
                    <h4 className="font-semibold mb-2">Power</h4>
                    <ul className="space-y-1 text-muted-foreground">
                      <li>• 25-30% battery reserve</li>
                      <li>• Emergency surface enabled</li>
                      <li>• Comms timeout: 5 min abort</li>
                    </ul>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
