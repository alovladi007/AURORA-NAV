'use client';

import Plot from '@/components/PlotlyChart';
import { SIMULATION_API } from '@/lib/api-config';
import { Choice, Lab, Metrics, Panel, Range, plotLayout, plotStyle, useExperiment } from '../lab';

const defaults = { fft_size: 64, cp_length: 16, modulation: 'qpsk', snr_db: 15, doppler_hz: 5, num_symbols: 20, seed: 42 };
type Result = {
  bit_errors: number; total_bits: number; ber: number; measured_snr_db: number;
  data_rate_kbps: number; spectral_efficiency: number; papr_db: number[]; pilot_gain: number[];
  ofdm_params: { num_data_carrying: number; num_pilot_subcarriers: number; subcarrier_spacing_hz: number };
  constellation: { real: number[]; imag: number[]; bins: number[] };
  waveform: { real: number[]; imag: number[] };
  spectrum: { frequency_hz: number[]; relative_power_db: number[] };
};

export default function OFDMModemPage() {
  const { params: p, update, result: r, error, pending, run } = useExperiment<typeof defaults, Result>(defaults);
  return (
    <Lab title="OFDM Acoustic Modem" action="Run Simulation" pending={pending} error={error}
      description="A seeded complex baseband experiment with additive white Gaussian noise and a residual frequency offset. Each symbol uses one average pilot estimate. Timing is assumed known."
      onRun={() => run(SIMULATION_API.OFDM_SIMULATE)}
      controls={<>
        <Choice label="Modulation" value={p.modulation} onChange={(modulation) => update({ modulation })}
          options={{ bpsk: 'BPSK', qpsk: 'QPSK', '16qam': '16-QAM' }} />
        <Choice label="FFT size" value={String(p.fft_size)} onChange={(next) => update({ fft_size: Number(next) })}
          options={{ 32: '32 bins', 64: '64 bins', 128: '128 bins', 256: '256 bins' }} />
        <Range label="Cyclic prefix" min={4} max={32} step={4} unit="samples" value={p.cp_length}
          onChange={(cp_length) => update({ cp_length })} />
        <Range label="Input SNR" min={0} max={30} value={p.snr_db} unit="dB" onChange={(snr_db) => update({ snr_db })} />
        <Range label="Residual offset" min={-100} max={100} value={p.doppler_hz} unit="Hz" onChange={(doppler_hz) => update({ doppler_hz })} />
        <Range label="Data symbols" min={1} max={40} value={p.num_symbols} onChange={(num_symbols) => update({ num_symbols })} />
        <p className="text-sm text-muted-foreground">Seed 42 · 48 kHz sampling. The offset is a narrowband approximation. The model omits multipath and Doppler resampling.</p>
      </>}>
      {r && <>
        <Panel title="Frame results" description="Nominal data rate includes pilots and cyclic prefix overhead. It excludes training and retransmissions.">
          <Metrics rows={[
            ['Payload errors', r.bit_errors + ' / ' + r.total_bits],
            ['Bit error rate', r.ber.toExponential(3)],
            ['Realized SNR', r.measured_snr_db.toFixed(2) + ' dB'],
            ['Nominal rate', r.data_rate_kbps.toFixed(2) + ' kbps'],
            ['Spectral efficiency', r.spectral_efficiency.toFixed(2) + ' bit/s/Hz'],
            ['Data / pilot bins', r.ofdm_params.num_data_carrying + ' / ' + r.ofdm_params.num_pilot_subcarriers],
          ]} />
        </Panel>
        <Panel title="Received constellation" description="Up to 512 equalized data points, colored by their signed FFT bin.">
          <Plot data={[{ x: r.constellation.real, y: r.constellation.imag, type: 'scatter', mode: 'markers',
            marker: { color: r.constellation.bins, colorscale: 'Viridis', showscale: true, size: 5 } }]}
            layout={{ ...plotLayout, xaxis: { title: 'In-phase' }, yaxis: { title: 'Quadrature', scaleanchor: 'x' } }}
            useResizeHandler style={plotStyle} />
        </Panel>
        <Panel title="Received spectrum" description="Mean bin power over the data symbols, relative to the strongest bin.">
          <Plot data={[{ x: r.spectrum.frequency_hz, y: r.spectrum.relative_power_db, type: 'scatter', mode: 'lines' }]}
            layout={{ ...plotLayout, xaxis: { title: 'Baseband frequency (Hz)' }, yaxis: { title: 'Relative power (dB)' } }}
            useResizeHandler style={plotStyle} />
        </Panel>
        <Panel title="First transmitted symbol" description="The leading cyclic prefix repeats the end of the symbol.">
          <Plot data={[{ y: r.waveform.real, name: 'In-phase', mode: 'lines' }, { y: r.waveform.imag, name: 'Quadrature', mode: 'lines' }]}
            layout={{ ...plotLayout, xaxis: { title: 'Sample index' }, yaxis: { title: 'Amplitude' },
              shapes: [{ type: 'rect', x0: -0.5, x1: p.cp_length - 0.5, yref: 'paper', y0: 0, y1: 1,
                fillcolor: 'rgba(59,130,246,0.12)', line: { width: 0 } }] }}
            useResizeHandler style={plotStyle} />
        </Panel>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <Panel title="Pilot gain" description="Magnitude of the mean received pilot estimate for each data symbol.">
            <Plot data={[{ y: r.pilot_gain, mode: 'lines+markers', name: 'Pilot gain' }]}
              layout={{ ...plotLayout, xaxis: { title: 'Symbol index' }, yaxis: { title: 'Relative magnitude' } }}
              useResizeHandler style={plotStyle} />
          </Panel>
          <Panel title="Peak-to-average power ratio" description="Computed on each transmitted data symbol, including its cyclic prefix.">
            <Plot data={[{ y: r.papr_db, type: 'bar', name: 'PAPR' }]}
              layout={{ ...plotLayout, xaxis: { title: 'Symbol index' }, yaxis: { title: 'PAPR (dB)' } }}
              useResizeHandler style={plotStyle} />
          </Panel>
        </div>
      </>}
    </Lab>
  );
}
