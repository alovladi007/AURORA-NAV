"use client";

import { useState } from "react";
import { api } from "@/lib/api";

type ModulationType = "bpsk" | "qpsk" | "8psk" | "16qam" | "64qam" | "256qam";

interface BERCurveData {
  snr_db: number[];
  ber: number[];
  modulation: string;
}

interface ConstellationData {
  points: {
    i: number[];
    q: number[];
    labels: number[];
  };
  order: number;
  bits_per_symbol: number;
}

interface LinkBudgetResult {
  domain: string;
  tx_power_db: number;
  path_loss_db: number;
  rx_signal_power_db: number;
  snr_db: number;
  capacity_bps: number;
  capacity_kbps: number;
  capacity_mbps: number;
  fade_margin_db: number;
  link_viable: boolean;
  notes: string;
}

export default function CommunicationsDemos() {
  const [selectedModulation, setSelectedModulation] = useState<ModulationType>("qpsk");
  const [berCurveData, setBerCurveData] = useState<BERCurveData | null>(null);
  const [constellationData, setConstellationData] = useState<ConstellationData | null>(null);
  const [linkBudgetResult, setLinkBudgetResult] = useState<LinkBudgetResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<"modulation" | "channel" | "linkbudget">("modulation");

  // Link budget parameters
  const [range, setRange] = useState(1000);
  const [frequency, setFrequency] = useState(25);
  const [txPower, setTxPower] = useState(180);

  const modulationTypes: { value: ModulationType; label: string }[] = [
    { value: "bpsk", label: "BPSK" },
    { value: "qpsk", label: "QPSK" },
    { value: "8psk", label: "8-PSK" },
    { value: "16qam", label: "16-QAM" },
    { value: "64qam", label: "64-QAM" },
    { value: "256qam", label: "256-QAM" },
  ];

  const fetchBERCurve = async () => {
    setLoading(true);
    try {
      const response = await api.post(
        `/api/v1/communications/modulations/${selectedModulation}/ber-curve`,
        {
          snr_min_db: 0,
          snr_max_db: 30,
          num_points: 50,
          use_theoretical: true,
        }
      );
      setBerCurveData(response.data);
    } catch (error) {
      console.error("Failed to fetch BER curve:", error);
    } finally {
      setLoading(false);
    }
  };

  const fetchConstellation = async () => {
    setLoading(true);
    try {
      const response = await api.get(
        `/api/v1/communications/modulations/${selectedModulation}/constellation`
      );
      setConstellationData(response.data);
    } catch (error) {
      console.error("Failed to fetch constellation:", error);
    } finally {
      setLoading(false);
    }
  };

  const calculateLinkBudget = async () => {
    setLoading(true);
    try {
      const response = await api.post(`/api/v1/communications/link-budget/acoustic`, {
        range_m: range,
        frequency_khz: frequency,
        tx_power_db: txPower,
        bandwidth_hz: 5000,
      });
      setLinkBudgetResult(response.data);
    } catch (error) {
      console.error("Failed to calculate link budget:", error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-7xl mx-auto">
        <h1 className="text-4xl font-bold text-gray-900 mb-2">
          Undersea Communications Demos
        </h1>
        <p className="text-gray-600 mb-8">
          Interactive demonstrations of acoustic, optical, and RF communication systems
        </p>

        {/* Tab Navigation */}
        <div className="border-b border-gray-200 mb-6">
          <nav className="-mb-px flex space-x-8">
            <button
              onClick={() => setActiveTab("modulation")}
              className={`py-4 px-1 border-b-2 font-medium text-sm ${
                activeTab === "modulation"
                  ? "border-blue-500 text-blue-600"
                  : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
              }`}
            >
              Modulation & BER
            </button>
            <button
              onClick={() => setActiveTab("channel")}
              className={`py-4 px-1 border-b-2 font-medium text-sm ${
                activeTab === "channel"
                  ? "border-blue-500 text-blue-600"
                  : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
              }`}
            >
              Channel Model
            </button>
            <button
              onClick={() => setActiveTab("linkbudget")}
              className={`py-4 px-1 border-b-2 font-medium text-sm ${
                activeTab === "linkbudget"
                  ? "border-blue-500 text-blue-600"
                  : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
              }`}
            >
              Link Budget
            </button>
          </nav>
        </div>

        {/* Modulation & BER Tab */}
        {activeTab === "modulation" && (
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-2xl font-semibold mb-6">Modulation Schemes & BER Analysis</h2>

            {/* Modulation Selection */}
            <div className="mb-6">
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Select Modulation Type
              </label>
              <select
                value={selectedModulation}
                onChange={(e) => setSelectedModulation(e.target.value as ModulationType)}
                className="mt-1 block w-full pl-3 pr-10 py-2 text-base border-gray-300 focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm rounded-md"
              >
                {modulationTypes.map((mod) => (
                  <option key={mod.value} value={mod.value}>
                    {mod.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Action Buttons */}
            <div className="flex gap-4 mb-6">
              <button
                onClick={fetchConstellation}
                disabled={loading}
                className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:bg-gray-400"
              >
                {loading ? "Loading..." : "Show Constellation"}
              </button>
              <button
                onClick={fetchBERCurve}
                disabled={loading}
                className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 disabled:bg-gray-400"
              >
                {loading ? "Loading..." : "Generate BER Curve"}
              </button>
            </div>

            {/* Results Display */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Constellation Diagram */}
              {constellationData && (
                <div className="border rounded-lg p-4">
                  <h3 className="text-lg font-medium mb-4">Constellation Diagram</h3>
                  <div className="bg-gray-100 p-4 rounded">
                    <div className="aspect-square relative">
                      <svg width="100%" height="100%" viewBox="-1.5 -1.5 3 3" className="border border-gray-300">
                        {/* Axes */}
                        <line x1="-1.5" y1="0" x2="1.5" y2="0" stroke="gray" strokeWidth="0.01" />
                        <line x1="0" y1="-1.5" x2="0" y2="1.5" stroke="gray" strokeWidth="0.01" />

                        {/* Constellation Points */}
                        {constellationData.points.i.map((i, idx) => (
                          <g key={idx}>
                            <circle
                              cx={i}
                              cy={-constellationData.points.q[idx]}
                              r="0.05"
                              fill="blue"
                            />
                            <text
                              x={i}
                              y={-constellationData.points.q[idx] - 0.1}
                              fontSize="0.1"
                              textAnchor="middle"
                              fill="black"
                            >
                              {constellationData.points.labels[idx]}
                            </text>
                          </g>
                        ))}
                      </svg>
                    </div>
                  </div>
                  <div className="mt-4 text-sm text-gray-600">
                    <p>Order: {constellationData.order} (M-ary)</p>
                    <p>Bits per symbol: {constellationData.bits_per_symbol}</p>
                  </div>
                </div>
              )}

              {/* BER Curve */}
              {berCurveData && (
                <div className="border rounded-lg p-4">
                  <h3 className="text-lg font-medium mb-4">BER vs SNR</h3>
                  <div className="bg-gray-100 p-4 rounded">
                    <p className="text-sm text-gray-600 mb-2">
                      Theoretical BER curve for {berCurveData.modulation.toUpperCase()}
                    </p>
                    <div className="space-y-1 text-xs font-mono">
                      {berCurveData.snr_db.slice(0, 10).map((snr, idx) => (
                        <div key={idx} className="flex justify-between">
                          <span>SNR: {snr.toFixed(1)} dB</span>
                          <span>BER: {berCurveData.ber[idx].toExponential(2)}</span>
                        </div>
                      ))}
                      <p className="text-gray-500 pt-2">
                        ... {berCurveData.snr_db.length - 10} more points
                      </p>
                    </div>
                  </div>
                  <div className="mt-4 text-sm text-gray-600">
                    <p>Data points: {berCurveData.snr_db.length}</p>
                    <p>SNR range: {berCurveData.snr_db[0].toFixed(1)} to {berCurveData.snr_db[berCurveData.snr_db.length - 1].toFixed(1)} dB</p>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Link Budget Tab */}
        {activeTab === "linkbudget" && (
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-2xl font-semibold mb-6">Acoustic Link Budget Calculator</h2>

            {/* Parameters */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Range (m)
                </label>
                <input
                  type="number"
                  value={range}
                  onChange={(e) => setRange(Number(e.target.value))}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Frequency (kHz)
                </label>
                <input
                  type="number"
                  value={frequency}
                  onChange={(e) => setFrequency(Number(e.target.value))}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  TX Power (dB re 1 µPa @ 1m)
                </label>
                <input
                  type="number"
                  value={txPower}
                  onChange={(e) => setTxPower(Number(e.target.value))}
                  className="mt-1 block w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
                />
              </div>
            </div>

            <button
              onClick={calculateLinkBudget}
              disabled={loading}
              className="px-6 py-3 bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:bg-gray-400 mb-6"
            >
              {loading ? "Calculating..." : "Calculate Link Budget"}
            </button>

            {/* Results */}
            {linkBudgetResult && (
              <div className="border rounded-lg p-6 bg-gray-50">
                <h3 className="text-lg font-semibold mb-4">Link Budget Results</h3>

                <div className={`mb-4 p-4 rounded ${linkBudgetResult.link_viable ? "bg-green-100" : "bg-red-100"}`}>
                  <p className="font-medium">
                    Link Status: {linkBudgetResult.link_viable ? "✓ Viable" : "✗ Not Viable"}
                  </p>
                  <p className="text-sm text-gray-700">
                    Fade Margin: {linkBudgetResult.fade_margin_db.toFixed(1)} dB
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <p className="text-gray-600">TX Power</p>
                    <p className="font-medium">{linkBudgetResult.tx_power_db.toFixed(1)} dB</p>
                  </div>
                  <div>
                    <p className="text-gray-600">Path Loss</p>
                    <p className="font-medium">{linkBudgetResult.path_loss_db.toFixed(1)} dB</p>
                  </div>
                  <div>
                    <p className="text-gray-600">RX Signal Power</p>
                    <p className="font-medium">{linkBudgetResult.rx_signal_power_db.toFixed(1)} dB</p>
                  </div>
                  <div>
                    <p className="text-gray-600">SNR</p>
                    <p className="font-medium">{linkBudgetResult.snr_db.toFixed(1)} dB</p>
                  </div>
                  <div className="col-span-2">
                    <p className="text-gray-600">Shannon Capacity</p>
                    <p className="font-medium">
                      {linkBudgetResult.capacity_kbps.toFixed(2)} kbps
                      ({linkBudgetResult.capacity_mbps.toFixed(3)} Mbps)
                    </p>
                  </div>
                </div>

                <div className="mt-4 text-xs text-gray-500">
                  {linkBudgetResult.notes}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Channel Model Tab */}
        {activeTab === "channel" && (
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-2xl font-semibold mb-6">Underwater Channel Model</h2>
            <p className="text-gray-600">
              Channel modeling tools including frequency-dependent attenuation (Thorp's formula),
              multipath simulation, and Doppler effects will be displayed here.
            </p>
            <div className="mt-4 p-4 bg-blue-50 border border-blue-200 rounded">
              <p className="text-sm text-blue-800">
                💡 Coming soon: Interactive channel impulse response visualization,
                delay spread analysis, and coherence bandwidth estimation.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
