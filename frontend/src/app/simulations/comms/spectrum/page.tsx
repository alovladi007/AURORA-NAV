'use client';

import Plot from '@/components/PlotlyChart';
import { SIMULATION_API } from '@/lib/api-config';
import { Choice, Lab, Metrics, Panel, Range, plotLayout, plotStyle, useExperiment } from '../lab';

const defaults = { signal_type: 'tone', carrier_freq_hz: 10000, snr_db: 10, fft_size: 1024, detection_threshold_db: 10 };
type Result = {
  energy_detection: {
    frequencies_hz: number[]; power_spectrum_db: number[]; detected_bands: [number, number][];
    noise_floor_db: number; threshold_db: number; occupied_bins: number; occupancy_pct: number;
    bin_width_hz: number; peak_bin_hz: number;
  };
  summary: { samples: number; seed: number };
};

export default function SpectrumPage() {
  const { params: p, update, result, error, pending, run } = useExperiment<typeof defaults, Result>(defaults);
  const signal = p.signal_type !== 'noise';
  const d = result?.energy_detection;
  const x = d?.frequencies_hz.map((f) => f / 1000);
  return (
    <Lab title="Spectrum Sensing" action="Analyze Spectrum" pending={pending} error={error}
      description="Explore how a threshold changes the apparent occupancy of a synthetic signal. The experiment uses complex samples generated in software."
      onRun={() => run(SIMULATION_API.SPECTRUM_SENSE, {
        signal_type: p.signal_type, sample_rate_hz: 48000, duration_s: 1,
        fft_size: p.fft_size, detection_threshold_db: p.detection_threshold_db,
        ...(signal ? { carrier_freq_hz: p.carrier_freq_hz, snr_db: p.snr_db } : {}),
      })}
      controls={<>
        <Choice label="Signal" options={{ tone: 'Single tone', qpsk: 'QPSK', noise: 'Noise only' }}
          value={p.signal_type} onChange={(signal_type) => update({ signal_type })} />
        {signal && <>
          <Range label="Carrier frequency" unit="Hz" min={1000} max={22000} step={500} value={p.carrier_freq_hz}
            onChange={(carrier_freq_hz) => update({ carrier_freq_hz })} />
          <Range label="Input SNR" unit="dB" min={-20} max={30} value={p.snr_db} onChange={(snr_db) => update({ snr_db })} />
        </>}
        <Choice label="FFT size" options={{ 256: '256', 512: '512', 1024: '1,024', 2048: '2,048', 4096: '4,096' }}
          value={String(p.fft_size)} onChange={(next) => update({ fft_size: Number(next) })} />
        <Range label="Threshold above floor" unit="dB" min={1} max={40} value={p.detection_threshold_db}
          onChange={(detection_threshold_db) => update({ detection_threshold_db })} />
        <p className="text-sm text-muted-foreground">One second at 48 kHz · seed 42. The floor estimate is the 10th percentile of the simulated spectrum.</p>
      </>}>
      {d && <>
        <Panel title="Power spectral density" description="Two-sided Welch estimate. Levels use normalized signal power per hertz and have no physical receiver calibration.">
          <Plot data={[
            { x, y: d.power_spectrum_db, mode: 'lines', name: 'Simulated PSD' },
            { x, y: x?.map(() => d.noise_floor_db), mode: 'lines', name: 'Estimated floor', line: { dash: 'dot' } },
            { x, y: x?.map(() => d.threshold_db), mode: 'lines', name: 'Threshold', line: { dash: 'dash' } },
          ]}
            layout={{ ...plotLayout, xaxis: { title: 'Frequency (kHz)' }, yaxis: { title: 'Normalized PSD (dB/Hz)' } }}
            useResizeHandler style={{ ...plotStyle, height: '380px' }} />
          <Metrics rows={[
            ['Above threshold', d.occupancy_pct.toFixed(2) + '%'],
            ['Bins above threshold', d.occupied_bins + ' / ' + d.frequencies_hz.length],
            ['Bin width', d.bin_width_hz.toFixed(2) + ' Hz'],
            ['Peak bin', d.peak_bin_hz.toFixed(2) + ' Hz'],
            ['Estimated floor', d.noise_floor_db.toFixed(2) + ' dB/Hz'],
            ['Threshold', d.threshold_db.toFixed(2) + ' dB/Hz'],
          ]} />
        </Panel>
        <Panel title="Above-threshold intervals" description="Each interval spans contiguous bin centers. Noise can cross the threshold. These intervals do not identify transmitters or available channels.">
          <p className="mb-3 text-sm">{d.detected_bands.length} intervals found. Showing up to the first 12.</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {d.detected_bands.slice(0, 12).map(([lo, hi]) => (
              <div key={lo} className="border rounded p-3 text-sm tabular-nums">
                {lo.toFixed(2)}{hi === lo ? '' : ' to ' + hi.toFixed(2)} Hz
              </div>
            ))}
          </div>
        </Panel>
      </>}
    </Lab>
  );
}
