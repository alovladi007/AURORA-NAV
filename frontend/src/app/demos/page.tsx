/**
 * Interactive simulation demos page.
 * Allows users to run and visualize navigation simulations.
 */
'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth-context';
import api from '@/lib/api';

export default function DemosPage() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const [activeDemo, setActiveDemo] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  const demos = [
    {
      type: 'ins_drift',
      name: 'INS Drift Simulator',
      description: 'Demonstrates unbounded position drift from IMU errors without corrections',
      expectedDrift: '1-2% of distance traveled',
      icon: '📊',
    },
    {
      type: 'dvl_aiding',
      name: 'DVL Aiding Demo',
      description: 'Shows drift reduction with Doppler Velocity Log aiding',
      expectedDrift: '< 0.2% of distance traveled',
      icon: '🌊',
    },
    {
      type: 'lbl_positioning',
      name: 'LBL Acoustic Positioning',
      description: 'Long Baseline positioning with GDOP analysis',
      expectedAccuracy: '< 2m CEP',
      icon: '📡',
    },
  ];

  const runSimulation = async (demoType: string) => {
    setLoading(true);
    setError(null);
    setResults(null);
    setActiveDemo(demoType);

    try {
      const config = {
        trajectory: {
          start: [0, 0],
          end: [1000, 0],
          speed: 2.0,
          dt: 0.1,
        },
        imu_grade: 'tactical',
      };

      const response = await api.post(`/api/v1/simulations/run/${demoType}`, config);
      setResults(response.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Simulation failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <nav className="bg-white shadow">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between h-16">
            <div className="flex items-center space-x-4">
              <button
                onClick={() => router.push('/orgs')}
                className="text-sm text-gray-500 hover:text-gray-700"
              >
                ← Back to Dashboard
              </button>
              <h1 className="text-2xl font-bold text-primary-600">Interactive Demos</h1>
            </div>
            <div className="flex items-center space-x-4">
              <span className="text-sm text-gray-700">{user?.full_name}</span>
              <button
                onClick={logout}
                className="px-4 py-2 text-sm font-medium text-gray-700 hover:text-gray-900"
              >
                Logout
              </button>
            </div>
          </div>
        </div>
      </nav>

      {/* Content */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h2 className="text-3xl font-bold text-gray-900">Navigation Simulation Demos</h2>
          <p className="mt-2 text-sm text-gray-600">
            Explore multi-sensor fusion for AUV navigation in GPS-denied environments
          </p>
        </div>

        {/* Demo Cards */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3 mb-8">
          {demos.map((demo) => (
            <div
              key={demo.type}
              className="bg-white overflow-hidden shadow rounded-lg hover:shadow-md transition-shadow"
            >
              <div className="p-6">
                <div className="flex items-center mb-4">
                  <span className="text-4xl mr-3">{demo.icon}</span>
                  <h3 className="text-lg font-medium text-gray-900">{demo.name}</h3>
                </div>
                <p className="text-sm text-gray-600 mb-4">{demo.description}</p>
                <div className="mb-4">
                  <span className="text-xs font-semibold text-primary-600">
                    {demo.expectedDrift || demo.expectedAccuracy}
                  </span>
                </div>
                <button
                  onClick={() => runSimulation(demo.type)}
                  disabled={loading && activeDemo === demo.type}
                  className="w-full px-4 py-2 border border-transparent text-sm font-medium rounded-md text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50"
                >
                  {loading && activeDemo === demo.type ? 'Running...' : 'Run Simulation'}
                </button>
              </div>
            </div>
          ))}
        </div>

        {/* Results Section */}
        {loading && (
          <div className="bg-white shadow rounded-lg p-8">
            <div className="flex items-center justify-center">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600"></div>
              <span className="ml-4 text-lg text-gray-700">Running simulation...</span>
            </div>
          </div>
        )}

        {error && (
          <div className="bg-red-50 border border-red-400 text-red-700 px-4 py-3 rounded mb-4">
            {error}
          </div>
        )}

        {results && !loading && (
          <div className="bg-white shadow rounded-lg p-6">
            <h3 className="text-xl font-bold mb-4">Simulation Results</h3>

            {results.type === 'ins_drift' && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Final Horizontal Error</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.errors.final_horizontal_error_m.toFixed(2)} m
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Drift Percentage</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.errors.drift_percent.toFixed(2)}%
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Distance Traveled</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.errors.distance_traveled_m.toFixed(0)} m
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Max Error</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.errors.max_horizontal_error_m.toFixed(2)} m
                    </p>
                  </div>
                </div>
                <div className="mt-4">
                  <p className="text-sm text-gray-600">IMU Grade: {results.imu_config.grade}</p>
                  <p className="text-sm text-gray-600">
                    Number of states: {results.true_trajectory.length}
                  </p>
                </div>
              </div>
            )}

            {results.type === 'dvl_aiding' && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">INS-Only Drift</p>
                    <p className="text-2xl font-bold text-red-600">
                      {results.improvement.ins_only_drift_percent.toFixed(2)}%
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">DVL-Aided Drift</p>
                    <p className="text-2xl font-bold text-green-600">
                      {results.improvement.dvl_aided_drift_percent.toFixed(2)}%
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Improvement Factor</p>
                    <p className="text-2xl font-bold text-primary-600">
                      {results.improvement.improvement_factor.toFixed(1)}x
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Distance Traveled</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.improvement.distance_traveled_m.toFixed(0)} m
                    </p>
                  </div>
                </div>
              </div>
            )}

            {results.type === 'lbl_positioning' && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">CEP (50%)</p>
                    <p className="text-2xl font-bold text-primary-600">
                      {results.cep_m.toFixed(2)} m
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">RMS Error</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.rms_error_m.toFixed(2)} m
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Valid Measurements</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.num_valid_measurements}
                    </p>
                  </div>
                  <div className="bg-gray-50 p-4 rounded">
                    <p className="text-sm text-gray-600">Transponders</p>
                    <p className="text-2xl font-bold text-gray-900">
                      {results.transponder_positions.length}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
